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
"""Mounts the file systems and starts Krux.

MicroPython runs this frozen module first. Krux expects /flash for internal
storage and /sd for the card, as on the K210. It never returns: what MicroPython
does next is to run boot.py again and to open a Python console.
"""

# pylint: disable=import-outside-toplevel,broad-except

import sys
import _system

MOUNT_TRIES = 3


def has_files(part):
    """Tells if there was ever a file system here: littlefs writes its name at the
    start of its first two blocks. What cannot be read counts as one."""
    start = bytearray(32)
    for block in (0, 1):
        try:
            part.readblocks(block, start, 0)
        except OSError:
            return True
        if b"littlefs" in start:
            return True
    return False


def mount_flash():
    """Mounts the internal storage, formatting it when there is none: on the first
    boot, or after Krux erased the user data and rebooted. One that is there but does
    not mount has the mnemonics of the user, so it stays as it is. Returns False then.
    This is from kkdao's ESP32-P4 port."""
    import vfs
    from esp32 import Partition

    part = Partition.find(Partition.TYPE_DATA, label="vfs")[0]
    for _ in range(MOUNT_TRIES):
        try:
            vfs.mount(vfs.VfsLfs2(part), "/flash")
            return True
        except OSError:
            pass
    if has_files(part):
        return False
    vfs.VfsLfs2.mkfs(part)
    vfs.mount(vfs.VfsLfs2(part), "/flash")
    return True


def start():
    """Prepares what Krux expects and runs it"""
    import _thread
    import k210_deflate

    # Krux relies on the defaults of the K210 firmware. This has to come before
    # anything imports deflate.
    sys.modules["deflate"] = k210_deflate

    # The battery indicator runs in a thread and draws on the screen from there
    _thread.stack_size(16 * 1024)

    mounted = mount_flash()

    from machine import SDCard

    SDCard.remount()

    if not mounted:
        from crash import show

        # After the SD card, where the settings may be
        show(
            "Storage not readable\n\nSaved mnemonics and settings were not loaded."
            " Nothing was erased.\n\nRestart to try again"
        )

    # pylint: disable=unused-import
    import boot


# Only run frozen code, never a module placed on the flash or on an SD card
sys.path[:] = [".frozen"]
try:
    start()
except BaseException as error:
    try:
        from crash import report

        report(error)
    except BaseException:
        pass  # such as no memory left
_system.restart()
