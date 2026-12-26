"""Fake hardware with the interface of the ESP32 machine module: pins, timers,
an SD card kept in a file, and an I2C bus with the chips of the board."""

import board
import hostsim
import os


class Chip:
    """An I2C device made of registers"""

    def __init__(self):
        self.regs = bytearray(256)

    def read(self, reg, count):
        return bytes(self.regs[reg : reg + count])

    def write(self, reg, data):
        self.regs[reg : reg + len(data)] = data


class FakeAXP2101(Chip):
    """Power management"""

    def __init__(self):
        super().__init__()
        self.regs[0x00] = 0x28  # USB and battery present
        self.regs[0x01] = 0x20  # charging
        self.regs[0x03] = 0x4A
        self.regs[0x34:0x36] = (3900).to_bytes(2, "big")

    def write(self, reg, data):
        if 0x48 <= reg <= 0x4A:
            self.regs[reg] &= ~data[0]  # interrupt flags clear by writing 1
            return
        super().write(reg, data)
        if reg == 0x10 and data[0] & 1:
            finish("POWER OFF")

    def press(self, pressed):
        self.regs[0x49] |= 0x02 if pressed else 0x01


class FakeFT6336(Chip):
    """Touch controller"""

    def press(self, x, y):
        self.regs[0x02:0x07] = bytes([1, x >> 8, x & 255, y >> 8, y & 255])

    def release(self):
        self.regs[0x02] = 0


class FakeCST816(Chip):
    """Touch controller that is given the register in a write of its own"""

    def write(self, reg, data):
        self.reg = reg
        assert not data or reg == 0xFE, "wrote on its configuration"

    def press(self, x, y):
        self.regs[0x02:0x07] = bytes([1, 0x80 | x >> 8, x & 255, y >> 8, y & 255])

    def release(self):
        self.regs[0x02] = 0


class FakeGT911:
    """Touch controller of the larger boards, whose registers have 16 bit addresses.
    It gives positions on the panel, and reports again and again until released."""

    def __init__(self):
        self.regs = bytearray(0x20)  # from 0x8140
        self.pressed = False

    def read(self, reg, count):
        return bytes(self.regs[reg - 0x8140 :][:count])

    def write(self, reg, data):
        assert (reg, len(data)) == (0x814E, 1), "wrote on its configuration"
        self.regs[0x0E] = 0x81 if self.pressed else data[0]

    def press(self, x, y):
        self.pressed = True
        x, y = x * 3 // 2, y * 3 // 2
        self.regs[0x0E] = 0x81
        self.regs[0x10:0x14] = bytes([x & 255, x >> 8, y & 255, y >> 8])

    def release(self):
        self.pressed = False
        self.regs[0x0E] = 0x80


class FakeOV5647:
    """Camera sensor, whose registers have 16 bit addresses"""

    def __init__(self):
        self.regs = {0x300A: 0x56, 0x300B: 0x47}

    def read(self, reg, count):
        return bytes(self.regs.get(reg + i, 0) for i in range(count))

    def write(self, reg, data):
        assert len(data) == 1
        self.regs[reg] = data[0]


class FakeOV5640(FakeOV5647):
    """It has to be powered to be used, and keeps its registers when it is not"""

    def __init__(self):
        self.regs = {0x300A: 0x56, 0x300B: 0x40}

    def read(self, reg, count):
        assert hostsim.camera_powered(), "camera without power"
        return super().read(reg, count)

    def write(self, reg, data):
        assert hostsim.camera_powered(), "camera without power"
        super().write(reg, data)


pmu = FakeAXP2101()
camera = FakeOV5647()
if board.config["type"] == "wave_43":
    touch = FakeGT911()
    chips = {0x14: touch, 0x36: camera}
elif board.config["type"] == "wave_s3_2":
    touch = FakeCST816()
    camera = FakeOV5640()
    chips = {0x15: touch, 0x3C: camera}
else:
    touch = FakeFT6336()
    chips = {0x34: pmu, 0x36: camera, 0x38: touch}


class Pin:
    """GPIO"""

    IN, OUT, PULL_UP, PULL_DOWN = 1, 3, 2, 1
    IRQ_RISING, IRQ_FALLING = 1, 2
    levels = {}
    handlers = {}

    def __init__(self, num, mode=IN, pull=None):
        self.num = num

    def value(self, *args):
        if args:
            Pin.levels[self.num] = args[0]
            return None
        return Pin.levels.get(self.num, 1)

    def irq(self, handler, trigger):
        Pin.handlers[self.num] = (self, handler, trigger)

    @staticmethod
    def drive(num, level):
        """Changes an input from outside"""
        before = Pin.levels.get(num, 1)
        Pin.levels[num] = level
        pin, handler, trigger = Pin.handlers.get(num, (None, None, 0))
        if before != level and trigger & (Pin.IRQ_RISING if level else Pin.IRQ_FALLING):
            handler(pin)


class ADC:
    """Analog input, only that of the battery"""

    uv = 1300000

    def __init__(self, pin):
        assert pin.num == {"wave_43": 20, "wave_s3_2": 5}[board.config["type"]]

    def read_uv(self):
        return ADC.uv


class I2C:
    """I2C master"""

    def __init__(self, port, *, scl, sda, freq):
        wires, self.addresses = {0: (8, 7)}, chips.keys()
        if board.config["type"] == "wave_s3_2":
            wires = {0: (47, 48), 1: (16, 21)}
            self.addresses = [{0x15}, {0x3C}][port]
        assert (scl.num, sda.num) == wires[port], "wrong I2C pins"

    def scan(self):
        return sorted(a for a in chips if a in self.addresses)

    def _chip(self, addr, addrsize):
        if addr not in chips or addr not in self.addresses:
            raise OSError(19)
        assert addrsize == (8 if addr in (0x15, 0x34, 0x38) else 16)
        return chips[addr]

    def writeto(self, addr, buf):
        self._chip(addr, 8).write(buf[0], bytes(buf[1:]))

    def readfrom(self, addr, count):
        chip = self._chip(addr, 8)
        return chip.read(chip.reg, count)

    def readfrom_mem(self, addr, reg, count, *, addrsize=8):
        return self._chip(addr, addrsize).read(reg, count)

    def writeto_mem(self, addr, reg, buf, *, addrsize=8):
        self._chip(addr, addrsize).write(reg, bytes(memoryview(buf)))


class PWM:
    """PWM output"""

    duties = {}

    def __init__(self, pin, *, freq, duty_u16):
        self.pin = pin
        PWM.duties[pin.num] = duty_u16

    def duty_u16(self, value):
        PWM.duties[self.pin.num] = value


class Timer:
    """Never fires"""

    ONE_SHOT, PERIODIC = 0, 1

    def __init__(self, num):
        assert 0 <= num <= 3

    def init(self, *, mode, period, callback):
        pass

    def deinit(self):
        pass


class UART:
    """Serial port. A script plugs a device in: a function that takes what is
    written and returns the answer"""

    device = None
    opened = None

    def __init__(self, port, baudrate, *, tx, rx, timeout, timeout_char):
        UART.opened = (port, baudrate, tx, rx)
        self.waiting = b""

    def write(self, data):
        data = data.encode() if isinstance(data, str) else bytes(data)
        if UART.device:
            self.waiting += UART.device(data) or b""
        return len(data)

    def read(self):
        data, self.waiting = self.waiting, b""
        return data or None


class WDT:
    """Krux feeds the watchdog while it waits for the user, which is when the
    script gets to act"""

    on_feed = None
    on_create = None

    def __init__(self, id=0, timeout=5000):
        if WDT.on_create:
            WDT.on_create()

    def feed(self):
        if WDT.on_feed:
            WDT.on_feed()


class SDCard:
    """The SD slot. An empty or missing image file means no card.
    As on the board, its power regulator can only be taken once."""

    powered = False

    def __init__(self):
        self.path = os.getenv("KRUX_SD")
        try:
            self.blocks = os.stat(self.path)[6] // 512 if self.path else 0
        except OSError:
            self.blocks = 0
        assert not SDCard.powered, "SD regulator already in use"
        SDCard.powered = True

    def info(self):
        if not self.blocks:
            raise OSError(116)
        return self.blocks * 512, 512

    def deinit(self):
        SDCard.powered = False

    def readblocks(self, block, buf):
        with open(self.path, "rb") as f:
            f.seek(block * 512)
            f.readinto(buf)

    def writeblocks(self, block, buf):
        with open(self.path, "r+b") as f:
            f.seek(block * 512)
            f.write(buf)

    def ioctl(self, op, arg):
        return {4: self.blocks, 5: 512}.get(op, 0)


def unique_id():
    return b"\x30\xed\xa0\x00\x00\x01"


def finish(reason, code=0):
    """Ends the program, keeping the contents of the flash"""
    print("[host]", reason)
    if os.getenv("KRUX_FLASH"):
        hostsim.flash_save(os.getenv("KRUX_FLASH"))
    hostsim.exit(code)


def reset():
    finish("RESET")
