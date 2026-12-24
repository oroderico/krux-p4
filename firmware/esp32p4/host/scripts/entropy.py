# A new seed out of a camera image, which has to be refused if too plain
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim

    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    user.choose("New Mnemonic")
    yield
    for frame in ("dark", "colourful"):
        hostsim.camera_load(FRAMES + frame + ".rgb565")
        for label in ("Via Camera", "12 words", "Yes"):
            user.choose(label)
            yield 8 if label == "Yes" else None
        user.shot(frame)
        user.tap(160, 200)
        yield
        user.shot(frame + "-result")
        if frame == "dark":
            user.expect("Insufficient!")
            user.tap(160, 200)
            yield
    user.expect("Shannon's entropy")
    user.tap(160, 200)
    yield
    user.expect("SHA256 of snapshot")
    user.tap(160, 200)
    yield
    user.shot("words")
    assert "BIP39" in user.text() or "12." in user.text(), user.text()
