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
"""Firmware update from the SD card, for chips with two firmware slots.

It takes the place of upgrade() in krux/firmware.py, which knows the bootloader of
the K210. What the user sees and has to put on the card is the same: firmware.bin,
which here is build/<name>/krux.bin, and its signature in firmware.bin.sig.

The new firmware goes to the slot that is not in use. It is only made the one to
start once what the slot holds has the hash that was signed and shown. If it then
does not get to run, the bootloader goes back to the previous one, see WDT in
machine.py.
"""

import binascii
import os
import struct
import signer
from embit import ec
from embit.util.secp256k1 import (
    ecdsa_signature_normalize,
    ecdsa_signature_parse_der,
)
from esp32 import Partition
from krux.display import display
from krux.firmware import file_sha256, fsize
from krux.hashes import sha256_hw
from krux.input import Input, BUTTON_ENTER, BUTTON_TOUCH
from krux.krux_settings import t
from krux.settings import SD_PATH
from krux.themes import theme
from krux.wdt import wdt
from machine import WDT

FIRMWARE_PATH = "/%s/firmware.bin" % SD_PATH
BLOCK_SIZE = 4096
CHUNK_SIZE = 16 * BLOCK_SIZE

# esp_image_header_t and one segment header come before esp_app_desc_t
APP_DESC = 32
HEADER_SIZE = APP_DESC + 48
IMAGE_MAGIC = 0xE9
APP_DESC_MAGIC = 0xABCD5432
FIRST_V3_CHIP = 300


class UpdateError(Exception):
    """Why the firmware cannot be installed, to be shown to the user"""


def describe(header):
    """Returns the device, the version, the chip and whether it is for v3 silicon,
    from the start of a firmware image. CMakeLists.txt sets the first two."""
    if (
        len(header) < HEADER_SIZE
        or header[0] != IMAGE_MAGIC
        or struct.unpack_from("<I", header, APP_DESC)[0] != APP_DESC_MAGIC
    ):
        raise UpdateError("Invalid firmware file")
    chip = struct.unpack_from("<H", header, 12)[0]
    min_revision = struct.unpack_from("<H", header, 15)[0]
    text = bytes(header[APP_DESC + 16 : HEADER_SIZE]).split(b"\x00")[0]
    try:
        device, version = text.decode().split(" ")
    except ValueError:
        raise UpdateError("Invalid firmware file")
    return device, version, chip, min_revision >= FIRST_V3_CHIP


def version_key(version):
    """Turns "26.11.0-p4.2" into something that can be compared. As in Krux, a part
    that is not a number, as in a beta, comes before any number."""
    parts = version.replace("-p4", "").split(".")
    return [int(p) if p.isdigit() else -1 for p in parts]


def check_header(header, current):
    """Returns the version of an image, if it can replace the current one"""
    device, version, chip, for_v3 = describe(header)
    my_device, my_version, my_chip, my_v3 = describe(current)
    if (device, chip) != (my_device, my_chip):
        raise UpdateError("Firmware not for this device")
    if for_v3 != my_v3:
        raise UpdateError("Firmware not for this chip revision")
    if version_key(version) <= version_key(my_version):
        raise UpdateError("Firmware not newer than current " + my_version)
    return version


def check_signature(firmware_hash):
    """Checks firmware.bin.sig against the public key in this firmware"""
    try:
        pubkey = ec.PublicKey.from_string(signer.SIGNER_PUBKEY)
    except:
        raise UpdateError("Invalid public key")
    try:
        with open(FIRMWARE_PATH + ".sig", "rb") as sig_file:
            sig = sig_file.read()
    except OSError:
        raise UpdateError(t("Missing signature file"))
    try:
        # Half of the signatures that openssl makes have a high S, which secp256k1
        # takes for wrong. Both forms say the same.
        sig = ecdsa_signature_normalize(ecdsa_signature_parse_der(sig))
        valid = pubkey.verify(ec.Signature(sig), firmware_hash)
    except:
        valid = False
    if not valid:
        raise UpdateError(t("Bad signature"))


def read_file_header():
    """Returns the start of the firmware file"""
    with open(FIRMWARE_PATH, "rb") as f:
        return f.read(HEADER_SIZE)


def read_slot_header(slot):
    """Returns the start of the firmware in a slot"""
    block = bytearray(BLOCK_SIZE)
    slot.readblocks(0, block)
    return block[:HEADER_SIZE]


def write_slot(slot, size, progress):
    """Copies the firmware file to a slot"""
    buffer = bytearray(CHUNK_SIZE)
    view = memoryview(buffer)
    done = 0
    with open(FIRMWARE_PATH, "rb") as f:
        while done < size:
            wdt.feed()
            progress(done * 100 // size)
            count = 0
            while count < min(CHUNK_SIZE, size - done):
                read = f.readinto(view[count:])
                if not read:
                    raise OSError("failed to read")
                count += read
            # Whole blocks, as flash is erased
            end = (count + BLOCK_SIZE - 1) // BLOCK_SIZE * BLOCK_SIZE
            for i in range(count, end):
                buffer[i] = 0xFF
            slot.writeblocks(done // BLOCK_SIZE, view[:end])
            done += count


def slot_sha256(slot, size):
    """Hashes the firmware in a slot"""
    buffer = bytearray(CHUNK_SIZE)
    view = memoryview(buffer)
    hasher = sha256_hw()
    for start in range(0, size, CHUNK_SIZE):
        wdt.feed()
        count = min(CHUNK_SIZE, size - start)
        blocks = (count + BLOCK_SIZE - 1) // BLOCK_SIZE
        slot.readblocks(start // BLOCK_SIZE, view[: blocks * BLOCK_SIZE])
        hasher.update(view[:count])
    return hasher.digest()


def status_text(text, highlight_prefix=""):
    """Shows a text alone on the screen"""
    display.clear()
    display.draw_centered_text(text, highlight_prefix=highlight_prefix)


def confirmed(inp):
    """Waits for the user. Only ENTER or a touch agree, a swipe does not"""
    inp.buttons_active = True
    return inp.wait_for_button() in (BUTTON_ENTER, BUTTON_TOUCH)


def install():
    """Checks firmware.bin and installs it, if the user agrees"""
    if not signer.SIGNER_PUBKEY:
        raise UpdateError("This build does not take updates from SD")
    inp = Input()
    status_text(t("New firmware detected.") + "\n\n" + t("Verifying…"))

    running = Partition(Partition.RUNNING)
    slot = running.get_next_update()
    current = read_slot_header(running)
    size = fsize(FIRMWARE_PATH)
    if size > slot.info()[3]:
        raise UpdateError("Firmware exceeds max size: %d" % slot.info()[3])
    firmware_hash = file_sha256(FIRMWARE_PATH)
    check_signature(firmware_hash)
    version = check_header(read_file_header(), current)

    status_text(
        "{}: {}\n\nSHA256:\n{}\n\n{}\n{}".format(
            t("Version"),
            version,
            binascii.hexlify(firmware_hash).decode(),
            t("TOUCH or ENTER to install."),
            t("Press PAGE to cancel."),
        ),
        ":",
    )
    if not confirmed(inp):
        display.clear()
        inp.wait_for_release()  # Wait for button release loading inputs on context
        return False

    # The firmware to go back to is about to be overwritten. This one got this far
    # with the screen, the card and the user's answer, so it becomes that one.
    WDT.confirm()
    write_slot(slot, size, lambda pct: status_text(t("Processing…") + "\n\n%d%%" % pct))
    # The card may be faulty, or give other data each time it is read. From here
    # on only what is in the slot counts.
    status_text(t("Verifying…"))
    if slot_sha256(slot, size) != firmware_hash:
        raise UpdateError(t("Bad signature"))
    check_header(read_slot_header(slot), current)
    slot.set_boot()  # checks the structure of the image too

    status_text(
        t("Upgrade complete.") + "\n\n\n" + t("Remove firmware files from SD Card?")
    )
    if confirmed(inp):
        try:
            os.remove(FIRMWARE_PATH)
            os.remove(FIRMWARE_PATH + ".sig")
        except OSError:
            pass  # such as a write protected card
    display.flash_text(t("Shutting down…"))
    return True


def upgrade():
    """Installs new firmware from the SD card. Returns whether it did"""
    WDT.paused = True
    try:
        return install()
    except UpdateError as e:
        display.flash_text(str(e), theme.error_color)
    except Exception as e:
        print("Update failed:", repr(e))
        display.flash_text("Error read/write data", theme.error_color)
    finally:
        WDT.paused = False
    return False
