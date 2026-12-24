# Firmware files that must not be installed, whatever the user says
import os

FILES = os.getenv("KRUX_OUT") + "/../update_files/"
PATH = "/sd/firmware.bin"
CARD = os.getenv("KRUX_SD")


def copy(source, target):
    with open(source, "rb") as f, open(target, "wb") as g:
        while True:
            data = f.read(65536)
            if not data:
                break
            g.write(data)


def put(name, sig=None):
    copy(FILES + name, PATH)
    copy(FILES + (sig or name) + ".sig", PATH + ".sig")


def steps():
    import vfs
    from hashlib import sha256
    import flash
    import ota_update
    import signer
    import umachine
    from esp32 import Partition
    from krux.input import BUTTON_ENTER, BUTTON_PAGE
    from machine import SDCard

    card = umachine.SDCard()
    vfs.VfsFat.mkfs(card)
    card.deinit()
    SDCard.remount()

    umachine.WDT.on_feed = None  # from here on nothing waits for the user
    messages = []
    answer = [BUTTON_ENTER]

    class FakeInput:
        def wait_for_button(self):
            return answer[0]

        def wait_for_release(self):
            pass

    ota_update.Input = FakeInput
    ota_update.display.flash_text = lambda text, *_: messages.append(text)
    current = flash.read(0x20000, 0x50000)

    def refused(message, untouched=True):
        messages.clear()
        assert ota_update.upgrade() is False, message
        assert [m for m in messages if message in m] or not message, (message, messages)
        assert Partition(Partition.BOOT).info()[2] == 0x20000, "would start another"
        assert flash.read(0x20000, 0x50000) == current, "damaged the current one"
        if untouched:
            assert flash.read(0x620000, 4096) == b"\xff" * 4096, "wrote before checking"

    # Without a key in the firmware, the way it is published
    put("good")
    key, signer.SIGNER_PUBKEY = signer.SIGNER_PUBKEY, ""
    refused("does not take updates")
    signer.SIGNER_PUBKEY = "03" + "ff" * 32
    refused("Invalid public key")
    signer.SIGNER_PUBKEY = key

    os.remove(PATH + ".sig")
    refused("Missing signature")
    for sig in (b"", b"\x30", b"\x00" * 71, os.urandom(71)):
        with open(PATH + ".sig", "wb") as f:
            f.write(sig)
        refused("Bad signature")
    put("good", "same_version")
    refused("Bad signature")
    with open(PATH, "r+b") as f:  # one bit
        f.seek(200000)
        byte = f.read(1)[0]
        f.seek(200000)
        f.write(bytes([byte ^ 1]))
    copy(FILES + "good.sig", PATH + ".sig")
    refused("Bad signature")
    for name, message in (
        ("other_key", "Bad signature"),
        ("same_version", "not newer"),
        ("older", "not newer"),
        ("beta", "not newer"),
        ("other_device", "not for this device"),
        ("other_chip", "not for this device"),
        ("v3_silicon", "chip revision"),
        ("not_firmware", "Invalid firmware"),
        ("short", "Invalid firmware"),
        ("too_big", "max size"),
    ):
        put(name)
        refused(message)

    put("good")
    answer[0] = BUTTON_PAGE
    refused("")
    answer[0] = BUTTON_ENTER

    # Both forms of a right signature are taken
    for name in ("good", "good_low"):
        with open(FILES + name, "rb") as f, open(FILES + name + ".sig", "rb") as g:
            firmware_hash = sha256(f.read()).digest()
            with open(PATH + ".sig", "wb") as h:
                h.write(g.read())
        ota_update.check_signature(firmware_hash)

    # The card fails half way
    put("good")
    writeblocks = Partition.writeblocks

    def failing(self, block, buf, offset=None):
        if block >= 32:
            raise OSError(5)
        writeblocks(self, block, buf)

    Partition.writeblocks = failing
    refused("Error read/write", untouched=False)
    Partition.writeblocks = writeblocks

    # A card that changes the file after the signature was checked
    file_sha256 = ota_update.file_sha256

    def swap_after(name):
        def swapping(path):
            result = file_sha256(path)
            copy(FILES + name, PATH)
            return result

        return swapping

    ota_update.file_sha256 = swap_after("other_key")
    refused("Bad signature", untouched=False)
    # ... and one that shows a new version to pass off an old one, really signed
    put("older")
    ota_update.file_sha256 = file_sha256
    read_file_header = ota_update.read_file_header
    with open(FILES + "good", "rb") as f:
        newer = f.read(ota_update.HEADER_SIZE)
    ota_update.read_file_header = lambda: newer
    refused("not newer", untouched=False)
    ota_update.read_file_header = read_file_header

    # What is installed next, by update_install.py
    put("good")
    messages.clear()
    print("refused everything")
    umachine.finish("SCRIPT DONE, off-screen pixels: 0")
    yield
