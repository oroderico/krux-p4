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
    from krux import bbqr
    from krux.kboard import kboard

    if not kboard.is_lite:  # which has no encryption
        from krux import kef

    # An empty input makes an empty stream, which is invalid, as on the K210
    for size in (1, 1000, 100 * 1024):
        data = bytes(i * i >> 5 & 0xFF for i in range(size))
        packed = bbqr.deflate_compress(data)
        assert bbqr.deflate_decompress(packed) == data
        assert kboard.is_lite or kef._reinflate(kef._deflate(data)) == data
    bomb = bbqr.deflate_compress(bytes(100 * 1024 + 1))
    calls = [bbqr.deflate_decompress]
    if not kboard.is_lite:
        calls.append(kef._reinflate)
    for call in calls:
        try:
            call(bomb)
        except ValueError as e:
            assert "size limit" in str(e), e
        else:
            raise AssertionError("no limit when decompressing")
    d = deflate.DeflateIO(BytesIO(bbqr.deflate_compress(b"krux" * 9)))
    assert (d.read(4), d.read(), d.read()) == (b"krux", b"krux" * 8, b"")


def check_qrcode():
    """The limits of a QR code, whatever the length of the data"""
    import qrcode

    def size(data):
        try:
            return len(qrcode.encode(data))
        except ValueError:
            return None

    largest = (177 * 177 + 7) // 8
    for unit, most in (("7", 7089), ("A", 4296), ("a", 2953), (b"\x00", 2953)):
        assert size(unit * most) == largest, (unit, size(unit * most))
        for length in (most + 1, 3918, 3919, 20000):
            assert length <= most or size(unit * length) is None, (unit, length)
    # Row by row, the last bit is the corner at the bottom right. The mask, which is
    # made of the same bits for both, is what changes it here.
    corners = {qrcode.encode(str(n))[-1] for n in range(40)}
    assert corners == {0, 1}, corners


def steps():
    check_crypto()
    check_qrcode()
    check_deflate()
    check_flash()
    yield
