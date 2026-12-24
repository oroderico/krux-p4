# The crypto self test (../selftest), and the flash and deflate modules
import os

SELFTEST = os.getenv("KRUX_SCRIPT").rsplit("/", 3)[0] + "/selftest/"


def check_crypto():
    import umachine
    from krux.display import display

    names = {}
    for path in (
        SELFTEST + "selftest.py",
        os.getenv("KRUX_OUT") + "/../selftest_vectors.py",
    ):
        with open(path) as f:
            exec(f.read(), names)
    on_feed, umachine.WDT.on_feed = umachine.WDT.on_feed, lambda: None
    failures = names["run"](display, names["VECTORS"])
    umachine.WDT.on_feed = on_feed
    user.shot("selftest")
    assert not failures


def check_flash():
    import flash

    import hostsim

    # Firmware must be out of reach, by the addresses of the K210 or its own
    for addr in (0x0, 0x2000, 0x4000, 0x80000, 0x390000, 0xCFF000):
        hostsim.flash_write(addr + 100, b"firmware")
        for call in (lambda: flash.erase(addr, 4096), lambda: flash.write(addr, b"x")):
            try:
                call()
            except ValueError:
                continue
            raise AssertionError("wrote outside of the user data at 0x%x" % addr)
        assert flash.read(addr + 100, 8) == b"firmware"
    flash.write(0xCF0000, b"x" * 8192)  # blank sectors can be filled, once
    try:
        flash.write(0xCF1000, b"y")
        raise AssertionError("overwrote a sector that was in use")
    except ValueError:
        pass
    flash.write(0xFFF010, b"krux")
    assert flash.read(0xFFF00F, 6) == b"\xffkrux\xff"
    flash.erase(0xFFF000, 4096)
    assert flash.read(0xFFF000, 4096) == b"\xff" * 4096


def check_deflate():
    """Same defaults as on the K210, and a limit for what comes out"""
    import deflate
    from io import BytesIO
    from krux import bbqr, kef

    # An empty input makes an empty stream, which is invalid, as on the K210
    for size in (1, 1000, 100 * 1024):
        data = bytes(i * i >> 5 & 0xFF for i in range(size))
        packed = bbqr.deflate_compress(data)
        assert bbqr.deflate_decompress(packed) == data
        assert kef._reinflate(kef._deflate(data)) == data
    bomb = bbqr.deflate_compress(bytes(100 * 1024 + 1))
    for call in (bbqr.deflate_decompress, kef._reinflate):
        try:
            call(bomb)
        except ValueError as e:
            assert "size limit" in str(e), e
        else:
            raise AssertionError("no limit when decompressing")
    d = deflate.DeflateIO(BytesIO(bbqr.deflate_compress(b"krux" * 9)))
    assert (d.read(4), d.read(), d.read()) == (b"krux", b"krux" * 8, b"")


def steps():
    check_crypto()
    check_deflate()
    check_flash()
    yield
