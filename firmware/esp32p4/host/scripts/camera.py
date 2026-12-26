# The camera modules on their own: geometry, QR codes, statistics, modes
import os
import time

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim
    import lcd
    import sensor
    import umachine
    from krux.camera import ZOOMED_MODE

    camera = user.ctx.camera
    regs = umachine.camera.regs

    def meter():
        """Weights of the zones the exposure is measured in"""
        return bytes(regs[0x5688 + i] for i in range(8))

    assert camera.cam_id == 0x5647
    assert regs[0x0100] == 0, "streaming before it is used"
    assert (regs[0x3A10], regs[0x3A0F]) == (0x38, 0x68)

    user.tap(160, 200)
    yield
    hostsim.camera_load(FRAMES + "marks.rgb565")
    camera.initialize_run()
    assert regs[0x0100] == 1
    img = sensor.snapshot()
    data = img.to_bytes()
    assert (img.width(), img.height(), len(data)) == (320, 240, 320 * 240 * 2)
    user.ctx.display.clear()
    user.ctx.display.to_landscape()
    user.ctx.display.render_image(img)
    user.ctx.display.to_portrait()
    # Upright on the screen: red and green on top, blue and white below
    user.shot("marks")
    corners = [hostsim.panel_pixel(x, y) for y in (60, 340) for x in (60, 260)]
    assert corners == [0xF800, 0x07E0, 0x001F, 0xFFFF], [hex(c) for c in corners]

    def scan(name, inverted=False):
        frames = hostsim.camera_load(FRAMES + name + ".rgb565")
        found = []
        start = time.ticks_us()
        for _ in range(frames):
            codes = camera.snapshot().find_qrcodes(find_inverted=inverted)
            found.append(codes[0].payload() if codes else None)
        elapsed = time.ticks_diff(time.ticks_us(), start) // frames
        read = sum(x is not None for x in found)
        print(name, "read", read, "of", frames, "at", elapsed, "us each")
        assert read == frames, name
        return found

    words = " ".join(["abandon"] * 11 + ["about"])
    assert scan("seed") == [words]
    assert scan("inverted", inverted=True) == [words]
    compact = scan("compact")[0]
    assert compact == bytes(16) or compact == bytes(16).decode(), compact
    # Not valid as text: has to come as bytes, untouched
    assert scan("binary") == [bytes(range(240, 256))]
    scan("psbt_pmofn")
    scan("psbt_ur")

    camera.toggle_camera_mode()
    assert regs[0x3A0F] == 0x28
    assert meter() == b"\x11" * 8
    assert camera.toggle_camera_mode() == ZOOMED_MODE
    # Only the zones in the middle, those in view: 5, 6, 9 and 10
    assert meter() == b"\x00\x00\x10\x01\x10\x01\x00\x00"
    assert scan("compact") == [compact]
    camera.toggle_camera_mode()
    assert meter() == b"\x11" * 8
    assert scan("seed") == [words]

    for name, low, high in (("colourful", 11, 99), ("dark", 0, 0)):
        hostsim.camera_load(FRAMES + name + ".rgb565")
        stats = sensor.snapshot().get_statistics()
        values = [stats.l_stdev(), stats.a_stdev(), stats.b_stdev()]
        print(name, values)
        assert all(low <= v <= high for v in values)

    # A restart leaves no image behind, even with the camera on
    hostsim.camera_load(FRAMES + "seed.rgb565")
    img = sensor.snapshot()
    assert any(img.to_bytes()) and img.find_qrcodes()[0].payload() == words
    hostsim.camera_wipe()
    assert not any(img.to_bytes()), "the image is still there"
    assert not img.find_qrcodes(), "the image for QR codes is still there"

    camera.stop_sensor()
    assert regs[0x0100] == 0

    # Without a camera
    del umachine.chips[0x36]
    try:
        sensor.reset()
        raise AssertionError("found a camera that is not there")
    except OSError as e:
        print(e)
