# The MIT License (MIT)

# Copyright (c) 2021-2024 Krux contributors

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
"""What happens when Krux stops with an error. There is no Python console to fall
back to: it would give whoever has a cable the keys that are in memory."""

import io
import sys
import time

SHOW_MS = 10000


def describe(error):
    """Returns the type of an error and where it was, but not its message, which may
    have data of the user"""
    trace = io.StringIO()
    sys.print_exception(error, trace)
    where = [
        line.strip()[5:].replace('"', "")
        for line in trace.getvalue().split("\n")
        if line.startswith("  File ")
    ]
    return type(error).__name__, where


def show(text):
    """Shows a text for a while, even if Krux did not start yet"""
    started = "krux.display" in sys.modules
    from krux.display import display

    if not started:
        display.initialize_lcd()
    display.to_portrait()
    display.clear()
    display.draw_centered_text(text)
    time.sleep_ms(SHOW_MS)


def report(error):
    """Tells about the error on the screen and on the serial port, for a while"""
    name, where = describe(error)
    print("Krux stopped:", name)
    for line in where:
        print(" ", line)

    if "krux.wdt" in sys.modules:
        from machine import WDT

        WDT.paused = True  # this is no proof that the firmware works
        sys.modules["krux.wdt"].wdt.feed()

    # The file and the line are enough to find it
    place = ",".join(where[-1].split(",")[:2]) if where else ""
    show("Krux stopped\n\n" + name + "\n" + place + "\n\nIt will restart")
