# Sets a tamper check code, and fills the unused flash with camera entropy
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"
FIRMWARE = ((0x2000, 0x8000), (0x10000, 0x1000), (0x20000, 0x400000))
CODE = "123456"


def steps():
    import flash
    import hostsim

    # Something that looks like firmware
    for start, size in FIRMWARE:
        for addr in range(start, start + size, 4096):
            hostsim.flash_write(addr, b"firmware" * 512)
    hostsim.camera_load(FRAMES + "colourful.rgb565")
    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    for label in ("Settings", "Security", "Tamper Check Code", "Yes"):
        user.choose(label)
        yield
    for _ in range(2):  # and again to confirm
        for digit in CODE:
            user.choose(digit)
            yield
        user.choose("Go")
        yield
    user.expect("Fill the flash with")
    user.choose("Yes")
    yield 1200
    user.shot("filling")
    for _ in range(100):
        yield 60
        if "Filling Flash" not in user.text():
            break
    yield
    # Krux moves on to this question only after filling everything
    user.expect("Enable?")
    user.shot("filled")
    for addr in range(0, 0x1000000, 4096):
        block = flash.read(addr, 4096)
        assert block != b"\xff" * 4096, "blank at 0x%x" % addr
        for start, size in FIRMWARE:
            if start <= addr < start + size:
                assert block == b"firmware" * 512, "damaged 0x%x" % addr
    user.choose("Yes")  # show the flash hash at boot
    yield
