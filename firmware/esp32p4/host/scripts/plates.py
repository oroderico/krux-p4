# Mnemonics scanned from punched metal plates, through the menus
import json
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim
    import umachine

    regs = umachine.camera.regs
    with open(FRAMES + "plates.json") as f:
        words12, words24 = json.load(f)
    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield

    def check_words(words):
        """The words are on the screen, over one or two pages"""
        for word in words:
            user.expect(word)

    user.choose("Load Mnemonic")
    yield
    for label in ("Via Manual Input", "Other Formats"):
        if label in user.text():
            user.choose(label)
            yield
    for kind, label in (
        ("tinyseed", "Tinyseed (scan)"),
        ("onekey", "OneKey KeyTag (scan)"),
        ("grid", "Binary Grid (scan)"),
    ):
        hostsim.camera_load(FRAMES + kind + ".rgb565")
        user.choose(label)
        yield
        user.choose("12 words")
        yield
        user.expect("Paint punched dots black")
        user.choose("Yes")
        yield 5
        user.shot(kind)
        user.expect("Review scanned data")
        assert regs[0x0100] == 0, "camera left on"
        user.tap(160, 200)
        yield
        user.shot(kind + "-grid")
        user.choose("Go")
        yield
        user.shot(kind + "-words")
        check_words(words12)
        user.choose("Esc")
        yield
        user.choose("Yes")
        yield
        user.shot("back")

    # 24 words, on the two sides of a plate
    hostsim.camera_load(FRAMES + "tinyseed_1.rgb565")
    user.choose("Tinyseed (scan)")
    yield
    user.choose("24 words")
    yield
    user.choose("Yes")
    yield 5
    user.tap(160, 200)  # takes the first side
    yield 5
    user.expect("Review scanned data")
    hostsim.camera_load(FRAMES + "tinyseed_2.rgb565")
    user.tap(160, 200)
    yield
    user.shot("24-grid")
    user.choose("Go")
    yield 5
    user.shot("24-words")
    check_words(words24)
