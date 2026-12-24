# The first start of the new firmware
import os
import time

FILES = os.getenv("KRUX_OUT") + "/../update_files/"


def steps():
    import flash
    from esp32 import Partition

    # Waiting for the user for a while is what ends the trial
    assert Partition.state() == "on trial", Partition.state()
    time.sleep_ms(2100)
    yield
    assert Partition(Partition.RUNNING).info()[2] == 0x620000
    assert Partition.state() == "valid", Partition.state()
    with open(FILES + "good", "rb") as f:
        good = f.read()
    assert flash.read(0x620000, len(good)) == good
    assert "firmware.bin" not in os.listdir("/sd")
    assert "firmware.bin.sig" not in os.listdir("/sd")
    user.shot("started")
    yield
