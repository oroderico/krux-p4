# A new firmware that is reset before it is confirmed. The
# files are still on the card: checking them again must not count as working.
import os
import time
import esp32
import umachine
import vfs

FILES = os.getenv("KRUX_OUT") + "/../update_files/"


def copy(source, target):
    with open(source, "rb") as f, open(target, "wb") as g:
        g.write(f.read())


card = umachine.SDCard()
vfs.mount(vfs.VfsFat(card), "/sd")
copy(FILES + "good", "/sd/firmware.bin")
copy(FILES + "good.sig", "/sd/firmware.bin.sig")
vfs.umount("/sd")
card.deinit()


def confirm():
    assert esp32.Partition.state() == "on trial", esp32.Partition.state()
    user.expect("Krux is a research")
    umachine.finish("RESET ON TRIAL")


esp32.Partition.mark_app_valid_cancel_rollback = confirm


def steps():
    time.sleep_ms(2100)
    yield
    raise AssertionError("the new firmware was never confirmed")
