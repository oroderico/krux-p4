# First boot, and a setting changed with the touch screen. Run reboot.py next.
def steps():
    user.shot("disclaimer")
    user.tap(160, 200)
    yield
    user.expect("I understand")
    user.shot("acknowledge")
    user.choose("I understand")
    yield
    user.shot("login")
    for label in ("Settings", "Hardware", "Display"):
        user.choose(label)
        yield
        user.shot(label)
    user.choose("Brightness")
    yield
    before = dict(PWM.duties)
    user.choose(">")
    yield
    pin = config["krux"]["pins"]["BACKLIGHT"]
    change = PWM.duties[pin] - before[pin]
    if config["board_info"].get("BACKLIGHT_INVERTED"):
        change = -change
    assert change > 0, "backlight did not change"
    user.shot("brightness")
    user.choose("Go")
    yield
    # The upper button goes up and the lower one down. The first press only shows
    # the selection.
    user.button("DOWN")
    yield
    start = user.selected
    order = ["Buttons", "Display", "Printer", "Touchscreen", "< Back"]
    user.button("DOWN")
    yield
    user.shot("down")
    assert user.selected == order[order.index(start) + 1], (start, user.selected)
    if "BUTTON_C" in config["krux"]["pins"]:
        user.button("BOOT")
        yield
        user.shot("up")
        assert user.selected == start, (start, user.selected)
    for _ in range(2):
        user.choose("< Back")
        yield
    user.expect("Load Mnemonic")
    user.shot("back")


from board import config
from umachine import PWM
