# Starts with a finger on the screen, which is not a broken touch: without it these
# boards have no way to select anything
import umachine

umachine.touch.press(160, 200)
umachine.Pin.drive(50, 0)
user._later(lambda: None)


def steps():
    from krux.kboard import kboard

    assert kboard.has_touchscreen and user.ctx.input.touch
    user.expect("Krux is a research")
    user._untap()
    yield 5
    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    user.expect("Load Mnemonic")
    user.shot("login")
