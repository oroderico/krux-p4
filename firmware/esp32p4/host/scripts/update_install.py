# The way a user installs a new firmware, starting with it on the card


def steps():
    from esp32 import Partition

    # The first screen that waits for the user
    user.expect("26.11.0-p4.2")
    user.expect("SHA256")
    user.shot("confirm")
    user.tap(160, 200)
    yield
    user.expect("Upgrade complete")
    user.shot("complete")
    assert Partition(Partition.BOOT).info()[2] == 0x620000
    user.tap(160, 200)
    yield
    raise AssertionError("did not turn off")
