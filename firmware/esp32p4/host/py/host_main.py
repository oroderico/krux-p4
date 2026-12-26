"""Starts the firmware on the fake hardware, playing a script as the user.

KRUX_FLASH: file with the flash contents, created if needed (a reboot is running
again with the same file). KRUX_SD: SD card image. KRUX_OUT: folder for the
screenshots. KRUX_PUBKEY: who signs updates.
KRUX_SCRIPT: Python file with a steps() generator, where each yield
waits for the screen to settle, or for some turns of a loop that keeps drawing if
it gives their number."""

import os
import sys
import time
import _system
import board
import crash
import esp32
import hostsim
import signer
import umachine

IDLE_FEEDS = 12
PRESS_MS = 60
BOOT = board.config["board_info"]["BOOT_KEY"]
TOUCH_IRQ = board.config["krux"]["pins"].get("TOUCH_IRQ", 50)

hostsim.flash_load(os.getenv("KRUX_FLASH") or "")
esp32.start()
# Never in a real build: the key of the updates that the scripts install
signer.SIGNER_PUBKEY = os.getenv("KRUX_PUBKEY") or ""


class User:
    """What a script can do"""

    def __init__(self):
        self.releases = []
        self.strings = []
        self.shots = 0
        self.selected = None
        self.out = os.getenv("KRUX_OUT") or "."

    @property
    def ctx(self):
        return sys.modules["krux.context"].ctx

    def shot(self, name):
        self.shots += 1
        hostsim.screenshot("%s/%02d-%s.ppm" % (self.out, self.shots, name))

    def watch(self):
        """Keeps track of the text on the screen"""
        display = sys.modules["krux.display"].display
        draw_string, clear = display.draw_string, display.clear

        def on_draw(x, y, text, *args, **kwargs):
            colors = args or tuple(kwargs.values())
            if len(colors) == 2 and colors[0] == 0:
                self.selected = text  # black text: the item buttons are on
            self.strings.append((x, y, text))
            draw_string(x, y, text, *args, **kwargs)

        def on_clear():
            self.strings.clear()
            clear()

        display.draw_string, display.clear = on_draw, on_clear

    def text(self):
        """Everything written since the screen was last cleared"""
        return "\n".join(s[2] for s in self.strings)

    def expect(self, text):
        """Fails unless the screen shows the text"""
        if text not in self.text():
            raise AssertionError("%r is not in %r" % (text, self.text()))

    def choose(self, label):
        """Taps on a text, the way a person picks a menu item or a key"""
        for x, y, text in reversed(self.strings):
            if text.strip() == label or (len(label) > 2 and label in text):
                self.tap(x + 4, y + board.config["krux"]["display"]["font"][1] // 2)
                return
        raise AssertionError("%r is not in %r" % (label, self.text()))

    def tap(self, x, y):
        umachine.touch.press(x, y)
        umachine.Pin.drive(TOUCH_IRQ, 0)
        self._later(self._untap)

    def _untap(self):
        umachine.touch.release()
        umachine.Pin.drive(TOUCH_IRQ, 1)

    def item(self, index):
        """Taps the center of a touch region: a menu item, a key..."""
        touch = self.ctx.input.touch
        xs = touch.x_regions or [0, board.config["lcd"]["height"]]
        ys = touch.y_regions or [0, board.config["lcd"]["width"]]
        cols = len(xs) - 1
        x, y = index % cols, index // cols
        self.tap((xs[x] + xs[x + 1]) // 2, (ys[y] + ys[y + 1]) // 2)

    def button(self, name):
        """BOOT or PWR, which not all boards can read. DOWN is the one that goes to
        the next item."""
        if name == "DOWN":
            has_both = "BUTTON_C" in board.config["krux"]["pins"]
            name = "PWR" if has_both else "BOOT"
        if name == "BOOT":
            umachine.Pin.drive(BOOT, 0)
            self._later(lambda: umachine.Pin.drive(BOOT, 1))
        else:
            umachine.pmu.press(True)
            self._later(lambda: umachine.pmu.press(False))

    def _later(self, what):
        self.releases.append((time.ticks_ms() + PRESS_MS, what))


user = User()
script = {"user": user}
with open(os.getenv("KRUX_SCRIPT")) as f:
    exec(f.read(), script)
steps = script["steps"]()
state = [None, 0, 0]  # last screen writes, idle feeds, feeds to wait


def on_feed():
    """Runs the next step when nothing was drawn or held for some feeds"""
    if user.releases:
        if time.ticks_ms() >= user.releases[0][0]:
            user.releases.pop(0)[1]()
        state[1] = 0
        return
    writes = hostsim.panel_stats()[0]
    if state[2]:
        state[2] -= 1
        if state[2]:
            return
    elif writes != state[0]:
        state[0], state[1] = writes, 0
        return
    else:
        state[1] += 1
        if state[1] < IDLE_FEEDS:
            return
    state[1] = 0
    try:
        state[2] = next(steps) or 0
    except StopIteration:
        umachine.finish("SCRIPT DONE, off-screen pixels: %d" % hostsim.panel_stats()[1])
    except Exception as e:
        sys.print_exception(e)
        user.shot("failure")
        hostsim.exit(3)


umachine.WDT.on_feed = on_feed
# Krux creates the watchdog right after the display, before drawing any page
umachine.WDT.on_create = user.watch

report = crash.report


def on_crash(error):
    """Ends as on the board, but with the whole error in the log"""
    _system.crashed = True
    sys.print_exception(error)
    report(error)
    if "on_crash" in script:
        script["on_crash"]()


crash.report = on_crash
import _boot

hostsim.exit(4)
