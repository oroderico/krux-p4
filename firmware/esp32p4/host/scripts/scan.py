# The whole cycle over QR codes: seed, animated PSBT, signed PSBT. Then a new
# seed from the camera.
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim
    import umachine

    regs = umachine.camera.regs
    hostsim.camera_load(FRAMES + "seedqr.rgb565")
    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    for label in ("Load Mnemonic", "QR Code"):
        user.choose(label)
        yield
    user.shot("seedqr")
    user.expect("abandon")
    for label in ("Esc", "Yes"):
        user.choose(label)
        yield
    hostsim.camera_load(FRAMES + "seed.rgb565")
    user.choose("QR Code")
    yield
    user.shot("words")
    assert regs[0x0100] == 0, "camera left on"
    user.expect("abandon")
    user.choose("Go")
    yield
    user.expect("73c5da0a")
    user.choose("Load Wallet")
    yield
    hostsim.camera_load(FRAMES + "psbt_ur.rgb565")
    for label in ("Sign", "PSBT", "Load from camera"):
        user.choose(label)
        yield
    for _ in range(8):
        user.shot("review")
        if "Sign to QR code" in user.text():
            break
        if "Proceed?" in user.text():
            user.choose("Yes")
        else:
            user.tap(160, 300)
        yield
    user.choose("Sign to QR code")
    yield
    user.shot("signed")
    user.tap(160, 440)
    yield
    user.expect("Done?")
    user.choose("Yes")
    yield

    # Camera modes, with nothing to read in view
    hostsim.camera_load(FRAMES + "marks.rgb565")
    user.choose("PSBT")
    yield
    user.choose("Load from camera")
    yield 5
    user.shot("preview")
    for mode in ("Anti-glare", "Zoomed", "Standard"):
        user.button("DOWN")
        yield 5
        user.expect(mode)
        user.shot(mode)
    assert regs[0x0100] == 1
    user.tap(160, 200)
    yield
    assert regs[0x0100] == 0, "camera left on"
    user.shot("closed")
