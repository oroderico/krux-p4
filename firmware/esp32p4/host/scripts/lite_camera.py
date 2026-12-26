# The OV5640 of the 2 inch board: geometry, QR codes, modes, and off when not in use
import os
import time

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim
    import sensor
    import umachine
    from krux.camera import ZOOMED_MODE, ANTI_GLARE_MODE

    camera = user.ctx.camera
    regs = umachine.camera.regs

    def meter():
        return bytes(regs[0x5688 + i] for i in range(8))

    assert camera.cam_id == 0x5640
    assert regs[0x3008] == 0x42 and not hostsim.camera_powered(), "on before it is used"
    assert (regs[0x3A10], regs[0x3A0F]) == (0x38, 0x68)
    assert (regs[0x3808] << 8 | regs[0x3809], regs[0x380A] << 8 | regs[0x380B]) == (480, 640)

    user.tap(120, 160)
    yield
    hostsim.camera_load(FRAMES + "marks.rgb565")
    camera.initialize_run()
    assert regs[0x3008] == 0x02 and hostsim.camera_powered()
    img = sensor.snapshot()
    user.ctx.display.clear()
    user.ctx.display.to_landscape()
    user.ctx.display.render_image(img)
    user.ctx.display.to_portrait()
    # Upright on the screen: red and green on top, blue and white below
    user.shot("marks")
    corners = [hostsim.panel_pixel(x, y) for y in (40, 270) for x in (40, 200)]
    assert corners == [0xF800, 0x07E0, 0x001F, 0xFFFF], [hex(c) for c in corners]

    def scan(name, inverted=False):
        frames = hostsim.camera_load(FRAMES + name + ".rgb565")
        found = []
        for _ in range(frames):
            codes = camera.snapshot().find_qrcodes(find_inverted=inverted)
            found.append(codes[0].payload() if codes else None)
        assert None not in found, name
        return found

    words = " ".join(["abandon"] * 11 + ["about"])
    assert scan("seed") == [words]
    assert scan("inverted", inverted=True) == [words]
    assert scan("binary") == [bytes(range(240, 256))]
    scan("psbt_pmofn")
    scan("psbt_ur")

    assert camera.toggle_camera_mode() == ANTI_GLARE_MODE
    assert regs[0x3A0F] == 0x28
    assert camera.toggle_camera_mode() == ZOOMED_MODE
    assert meter() == b"\x00\x00\x10\x01\x10\x01\x00\x00"
    scan("compact")
    camera.toggle_camera_mode()
    assert meter() == b"\x11" * 8

    for mirror, flip, want in ((1, 0, (0x01, 0x41)), (0, 1, (0x07, 0x47)), (0, 0, (0x07, 0x41))):
        sensor.set_hmirror(mirror)
        sensor.set_vflip(flip)
        assert (regs[0x3821], regs[0x3820]) == want

    camera.stop_sensor()
    assert regs[0x3008] == 0x42 and not hostsim.camera_powered(), "camera left on"
    camera.initialize_run()
    img = sensor.snapshot()
    hostsim.camera_wipe()
    assert not any(img.to_bytes()), "the image is still there"
    camera.stop_sensor()

    del umachine.chips[0x3C]
    try:
        sensor.reset()
        raise AssertionError("found a camera that is not there")
    except OSError as e:
        print(e)
