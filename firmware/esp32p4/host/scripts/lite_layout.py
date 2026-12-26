# Krux Lite: the screens where the 10x20 font has the least room
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim
    from krux.context import ctx
    from krux.pages.login import Login

    user.shot("disclaimer")
    user.tap(120, 160)
    yield
    user.shot("disclaimer2")
    user.choose("I understand")
    yield
    user.choose("About")
    yield
    user.tap(120, 160)
    yield
    user.shot("about")
    user.tap(120, 160)
    yield
    user.choose("New Mnemonic")
    yield
    user.choose("Via D6")
    yield
    user.shot("d6")
    user.choose("24 words")
    yield
    for _ in range(3):
        user.shot("dice")
        if "Proceed?" in user.text():
            user.choose("Yes")
            yield
            continue
        user.tap(120, 160)
        yield
    # Straight to a seed of 24 words, the longest ones there are
    words = ["abstract"] * 24
    page = Login(ctx)
    page.display_mnemonic(" ".join(words), title="BIP39", suffix="Mnemonic", fingerprint="73c5da0a")
    user.shot("words24")
    from krux.pages.mnemonic_editor import MnemonicEditor

    editor = MnemonicEditor(ctx, " ".join(["abandon"] * 23 + ["art"]))
    ctx.display.clear()
    editor._map_words(0, 0)
    user.shot("editor24")
