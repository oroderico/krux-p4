# The MIT License (MIT)

# Copyright (c) 2021-2024 Krux contributors

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
"""The MaixPy flavour of the machine module, on top of MicroPython's own"""

# The "u" prefix skips this file and reaches the built-in module
from umachine import *
import time
import umachine
import vfs
import _system
from esp32 import Partition


def reset():
    """Restarts the board, after wiping the memory"""
    _system.restart()


def _reg_bytes(buf):
    """MaixPy accepts a plain int as the content of a register"""
    return bytes([buf]) if isinstance(buf, int) else buf


class I2C:
    """I2C bus master"""

    I2C0 = 0
    I2C1 = 1

    def __init__(self, port, freq=400000, scl=None, sda=None):
        self._bus = umachine.I2C(
            port, scl=umachine.Pin(scl), sda=umachine.Pin(sda), freq=freq
        )

    def scan(self):
        """Returns the addresses of the devices that answer"""
        return self._bus.scan()

    def readfrom(self, addr, nbytes):
        """Reads nbytes from a device"""
        return self._bus.readfrom(addr, nbytes)

    def writeto(self, addr, buf):
        """Writes buf to a device"""
        return self._bus.writeto(addr, buf)

    def readfrom_mem(self, addr, memaddr, nbytes, mem_size=8):
        """Reads nbytes from a register, whose address has mem_size bits"""
        return self._bus.readfrom_mem(addr, memaddr, nbytes, addrsize=mem_size)

    def writeto_mem(self, addr, memaddr, buf, mem_size=8):
        """Writes to a register, whose address has mem_size bits"""
        self._bus.writeto_mem(addr, memaddr, _reg_bytes(buf), addrsize=mem_size)


class Timer:
    """Hardware timer. In PWM mode it is only a handle to pass to PWM"""

    TIMER0 = 0
    TIMER1 = 1
    TIMER2 = 2
    CHANNEL0 = 0
    CHANNEL1 = 1
    CHANNEL2 = 2
    CHANNEL3 = 3
    MODE_ONE_SHOT = 0
    MODE_PERIODIC = 1
    MODE_PWM = 2

    def __init__(self, timer, channel, mode=MODE_ONE_SHOT, period=1000, callback=None):
        # pylint: disable=unused-argument
        self._timer = None
        if mode != Timer.MODE_PWM:
            self._timer = umachine.Timer(timer)
            self._timer.init(
                mode=(
                    umachine.Timer.PERIODIC
                    if mode == Timer.MODE_PERIODIC
                    else umachine.Timer.ONE_SHOT
                ),
                period=period,
                callback=callback,
            )

    def deinit(self):
        """Stops the timer"""
        if self._timer is not None:
            self._timer.deinit()


class PWM:
    """PWM output, with the duty cycle as a percentage"""

    def __init__(self, timer, freq, duty, pin, enable=True):
        # pylint: disable=unused-argument
        from board import config

        # Krux only uses it for the backlight, that some boards turn on with a low level
        self._inverted = config["board_info"].get("BACKLIGHT_INVERTED", False)
        self._pwm = umachine.PWM(
            umachine.Pin(pin), freq=freq, duty_u16=self._to_u16(duty if enable else 0)
        )

    def _to_u16(self, duty):
        value = max(0, min(100, int(duty))) * 65535 // 100
        return 65535 - value if self._inverted else value

    def duty(self, value):
        """Sets the duty cycle"""
        self._pwm.duty_u16(self._to_u16(value))


class UART:
    """Serial port, on the pins given to it through fpioa_manager"""

    UART2 = 2

    def __init__(self, port, baudrate):
        from board import config
        from fpioa_manager import fm

        pins = [
            fm.get_pin_by_function(f) for f in (fm.fpioa.UART2_TX, fm.fpioa.UART2_RX)
        ]
        # The pins come from the settings, where any number can be typed. One of
        # them would turn the radio chip on, and others drive parts of the board.
        for pin in pins:
            if pin not in config["board_info"]["FREE_PINS"]:
                raise ValueError("pin %s is not free" % pin)
        if pins[0] == pins[1]:
            raise ValueError("TX and RX on the same pin")
        # Reads wait 10 ms for more data, as on the K210
        self._uart = umachine.UART(
            port, baudrate, tx=pins[0], rx=pins[1], timeout=10, timeout_char=10
        )

    def write(self, data):
        """Sends data"""
        return self._uart.write(data)

    def read(self):
        """Returns what has arrived, or None"""
        return self._uart.read()


class WDT:
    """Watchdog, which is also how a new firmware proves that it works. The
    bootloader has it on trial, and a reset brings the previous one back, until
    confirm() is called. Krux feeds the watchdog as it waits for the user, but also
    a few times before, so that has to go on for a while."""

    TRIAL_MS = 2000

    on_trial = True
    paused = False  # by the updater, which feeds it for other reasons
    _since = None

    # pylint: disable=redefined-builtin
    def __init__(self, id=0, timeout=5000):
        self._wdt = umachine.WDT(id=id, timeout=timeout)

    def feed(self):
        """Restarts the count"""
        self._wdt.feed()
        if WDT.on_trial and not WDT.paused:
            now = time.ticks_ms()
            if WDT._since is None:
                WDT._since = now
            elif time.ticks_diff(now, WDT._since) >= WDT.TRIAL_MS:
                WDT.confirm()

    @staticmethod
    def confirm():
        """Ends the trial of this firmware"""
        WDT.on_trial = False
        try:
            Partition.mark_app_valid_cancel_rollback()
        except OSError:
            pass  # nothing to confirm


class SDCard:
    """The SD slot, mounted at /sd"""

    MOUNT_POINT = "/sd"
    _card = None

    @staticmethod
    def remount():
        """Mounts the card, picking up one inserted or swapped since last time.
        As in MaixPy, does not raise without a card: accessing /sd does."""
        from board import config

        if "sdcard" not in config:
            return
        if SDCard._card is not None:
            try:
                vfs.umount(SDCard.MOUNT_POINT)
            except OSError:
                pass
            SDCard._card.deinit()
            SDCard._card = None
        card = None
        try:
            card = umachine.SDCard()
            card.info()  # fails at once without a card
            vfs.mount(card, SDCard.MOUNT_POINT)
            SDCard._card = card
        except OSError:
            if card is not None:
                card.deinit()
