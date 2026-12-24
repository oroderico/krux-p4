"""esp32.Partition over the fake flash chip, and what the bootloader does"""

import hostsim

BLOCK = 4096
SLOTS = (0x20000, 0x620000)
SLOT_SIZE = 0x600000
OTADATA = 0x1E000
STATES = ("new", "on trial", "valid", "aborted")


def _read_otadata():
    """Returns the slot to start and its state. The format is not ESP-IDF's"""
    data = bytearray(6)
    hostsim.flash_readinto(OTADATA, data)
    return (data[4], data[5]) if data[:4] == b"FAKE" else (0, 2)


def _write_otadata(slot, state):
    hostsim.flash_erase(OTADATA, BLOCK)
    hostsim.flash_write(OTADATA, b"FAKE" + bytes([slot, state]))


def _bootloader():
    """Chooses the slot, leaving a firmware that did not prove to work"""
    slot, state = _read_otadata()
    if state == 1:
        slot, state = 1 - slot, 2
        _write_otadata(slot, state)
    elif state == 0:
        _write_otadata(slot, 1)
    return slot


class Partition:
    """Partitions, as in boards/partitions-16MB.csv"""

    TYPE_APP = 0
    TYPE_DATA = 1
    BOOT = 0
    RUNNING = 1
    _running = None

    def __init__(self, addr, size=SLOT_SIZE):
        if addr in (Partition.BOOT, Partition.RUNNING):
            slot = _read_otadata()[0] if addr == 0 else Partition._running
            addr = SLOTS[slot]
        self.addr, self.size = addr, size

    @staticmethod
    def find(kind, label=None):
        """Finds partitions"""
        return [Partition(0xD00000, 0x300000)] if label == "vfs" else []

    @staticmethod
    def state():
        """The state of the slot to start, only here"""
        return STATES[_read_otadata()[1]]

    @staticmethod
    def mark_app_valid_cancel_rollback():
        """Ends the trial of a new firmware"""
        slot, state = _read_otadata()
        if state != 2:
            _write_otadata(slot, 2)

    def info(self):
        """Type, subtype, address, size, label and encryption"""
        return (0, 16, self.addr, self.size, "", False)

    def get_next_update(self):
        """The other slot"""
        return Partition(SLOTS[1 - SLOTS.index(self.addr)])

    def set_boot(self):
        """Makes this slot the one to start"""
        _write_otadata(SLOTS.index(self.addr), 0)

    def readblocks(self, block, buf, offset=0):
        """Reads"""
        hostsim.flash_readinto(self.addr + block * BLOCK + offset, buf)

    def writeblocks(self, block, buf, offset=None):
        """Writes, erasing first unless there is an offset"""
        if offset is None:
            offset = 0
            hostsim.flash_erase(self.addr + block * BLOCK, len(buf))
        hostsim.flash_write(self.addr + block * BLOCK + offset, buf)

    def ioctl(self, op, arg):
        """Block device control"""
        if op == 4:
            return self.size // BLOCK
        if op == 5:
            return BLOCK
        if op == 6:
            return hostsim.flash_erase(self.addr + arg * BLOCK, BLOCK)
        return 0


def start():
    """What happens before the firmware runs, once the flash is loaded"""
    Partition._running = _bootloader()
