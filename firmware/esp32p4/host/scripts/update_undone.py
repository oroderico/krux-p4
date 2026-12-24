# The start after that one: the previous firmware is back


def steps():
    from esp32 import Partition

    assert Partition(Partition.RUNNING).info()[2] == 0x20000
    assert Partition(Partition.BOOT).info()[2] == 0x20000
    # It finds the same update on the card, and offers it again
    user.expect("26.11.0-p4.2")
    yield
