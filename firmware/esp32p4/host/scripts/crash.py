# Krux stops with an error, with a mnemonic loaded and the screen in landscape
import os
import sys

SECRET = "abandon"


def on_crash():
    text = user.text()
    user.shot("stopped")
    assert "Krux stopped" in text and "ValueError" in text, text
    assert "line" in text, text
    assert SECRET not in text, text
    import crash
    from machine import WDT

    assert WDT.paused
    # Neither the screen nor the serial port tell what the error says
    try:
        raise ValueError(SECRET)
    except ValueError as e:
        assert SECRET not in str(crash.describe(e)), crash.describe(e)
    import _system

    _system.crashed = False
    # ... and _boot.py goes on to restart


def steps():
    import crash
    from krux.display import display

    crash.SHOW_MS = 100
    display.to_landscape()

    def broken(*_):
        raise ValueError(SECRET)

    # What the menus call in a loop, out of any try of Krux
    sys.modules["krux.context"].ctx.input.wait_for_button = broken
    user.tap(160, 200)
    yield
