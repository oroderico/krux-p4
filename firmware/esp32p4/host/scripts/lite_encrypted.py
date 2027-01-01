# Krux Lite: encrypted QR codes of the seed. One made without the code of Krux is loaded,
# and then the one that Lite makes of the same seed is shown to its own camera.
import os
import qrcode
import time

FRAMES = os.getenv("KRUX_OUT") + "/../"
OWN = os.getenv("KRUX_OUT") + "/own.rgb565"
WIDTH, HEIGHT = 480, 640


def pause():
    """The touch controller joins touches that are too close. The camera draws all the
    time, so there is no idle moment to wait for, and the feeds are counted"""
    start = time.ticks_ms()
    while time.ticks_ms() < start + 300:
        yield 5


def type_key(text):
    user.choose("Type Key")
    yield
    for key in text:
        user.choose(key)
        yield
    user.choose("Go")
    yield
    user.expect("(%d): %s" % (len(text), text))


def load(key, *expected):
    user.choose("Load Mnemonic")
    yield
    user.choose("QR Code")
    yield
    user.shot("asks")
    for text in ("KEF Encrypted", "AES-GCM", "Decrypt?") + expected:
        user.expect(text)
    user.choose("Yes")
    yield
    yield from type_key(key)
    user.choose("Yes")
    yield


class Spy:
    """Keeps the text and the modules of the codes shown"""

    shown = []

    @staticmethod
    def encode(data):
        code = qrcode.encode(data)
        Spy.shown.append((data, bytes(code)))
        return code


def photograph(code):
    """What the camera sees of a code that fills most of the picture"""
    side = int((len(code) * 8) ** 0.5)
    cell = 400 // (side + 8)
    left, top = (WIDTH - side * cell) // 2, (HEIGHT - side * cell) // 2
    light, dark = b"\xff\xff", b"\x00\x00"
    blank = light * WIDTH
    with open(OWN, "wb") as f:
        for _ in range(top):
            f.write(blank)
        for y in range(side):
            row = b"".join(
                (dark if code[n >> 3] >> (n & 7) & 1 else light) * cell
                for n in range(y * side, (y + 1) * side)
            )
            line = light * left + row
            line += light * (WIDTH - len(line) // 2)
            for _ in range(cell):
                f.write(line)
        for _ in range(HEIGHT - top - side * cell):
            f.write(blank)


def check_strength():
    from krux.pages.encrypted_backup import key_strength

    for key, strength in (
        ("krux", "Weak"),
        ("Password1!", "Weak"),
        ("Senha123", "Weak"),
        ("Password1234", "Weak"),
        ("a" * 41, "Weak"),
        ("four words are few", "Medium"),
        ("same same same same same same", "Weak"),
        ("correcthorsebatterystaple", "Medium"),
        ("7hR!q2Lp#9xVb4Tz", "Medium"),
        ("7hR!q2Lp#9xVb4TzWm5&", "Strong"),
        ("grab ozone drill fiber curtain grace", "Strong"),
        ("0123456789abcdef0123456789abcdef", "Strong"),
        ("163524" * 5, "Strong"),
    ):
        assert key_strength(key) == strength, (key, key_strength(key))


def steps():
    import hostsim
    from krux.pages import qr_view

    qr_view.qrcode = Spy

    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield

    from krux.pages import Page

    errors = []
    Page.flash_error = lambda self, text: errors.append(text)

    # The wrong key first
    hostsim.camera_load(FRAMES + "encrypted.rgb565")
    yield from load("wrong", "73c5da0a", "100000")
    assert errors == ["Failed to decrypt"], errors
    while "Load Mnemonic" not in user.text():
        user.choose("< Back")
        yield
    yield from load("krux")
    user.expect("73c5da0a")
    user.expect("about")
    user.shot("loaded")
    user.choose("Go")
    yield
    user.choose("Load Wallet")
    yield

    for label in ("Backup", "QR Code"):
        user.choose(label)
        yield
    user.shot("formats")
    assert "Plaintext" not in user.text(), user.text()
    names = [s[2] for s in user.strings if "QR" in s[2]]
    assert names[0] == "Encrypted QR Code", names
    for label in ("Compact SeedQR", "SeedQR"):
        user.choose(label)
        yield
        user.shot("not-encrypted")
        user.expect("This code is not\nencrypted")
        user.choose("No")
        yield
    check_strength()
    user.choose("Encrypted QR Code")
    yield
    yield from type_key("krux")
    user.shot("strength")
    user.expect("Weak")
    user.expect("Use 6 random\nwords")
    user.choose("Yes")
    yield
    user.shot("why-camera")
    hostsim.camera_load(FRAMES + "colourful.rgb565")
    user.choose("Yes")
    yield from pause()
    user.shot("camera")
    user.tap(120, 160)
    start = time.ticks_ms()
    while "Use fingerprint" not in user.text():
        assert time.ticks_ms() < start + 5000, user.text()
        yield 5
    yield from pause()
    user.shot("id")
    user.expect("73c5da0a")
    user.choose("Yes")
    yield
    user.shot("encrypted")
    text, code = Spy.shown[-1]
    print("ENCRYPTED", text)
    photograph(code)
    user.tap(120, 160)
    yield
    user.choose("Back to Menu")
    yield

    # The copy is tested: a code of another key, one that is not encrypted, and the right one
    said = []
    Page.flash_success = lambda self, text: said.append(text)
    errors.clear()
    for frame, key in ((OWN, "wrong"), (FRAMES + "seed.rgb565", None), (OWN, "krux")):
        user.shot("test-copy")
        user.expect("Test your copy?")
        hostsim.camera_load(frame)
        user.choose("Yes")
        yield
        if key:
            user.expect("Decrypt?")
            user.choose("Yes")
            yield
            yield from type_key(key)
            user.choose("Yes")
            yield
    assert errors == ["Failed to decrypt", "Copy not tested"], errors
    assert said == ["The copy opens this seed"], said
    user.expect("Numbers")

    # Off and on again, as far as the seed goes
    from krux.context import ctx
    from krux.pages.login import Login

    ctx.wallet = None
    page = Login(ctx)
    hostsim.camera_load(OWN)
    yield from read_back(page)


def read_back(page):
    from krux.pages.encryption_ui import KEFEnvelope
    from krux.pages.qr_capture import QRCodeCapture

    # The page waits for the user, so its answers are given here
    data, _ = QRCodeCapture(page.ctx).qr_capture_loop()
    from krux.baseconv import base_decode

    envelope = KEFEnvelope(page.ctx)
    assert envelope.parse(base_decode(data, 43))
    setattr(envelope, "__key", "krux")  # MicroPython does not mangle names
    assert envelope.unseal_ui(prompt_decrypt=False) == bytes(16)
    print("READ BACK", envelope.label, envelope.version_name, envelope.iterations)
    print("STORED", os.listdir("/flash"))
    assert "seeds.json" not in os.listdir("/flash")
    yield
