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

"""Krux Lite asks if a new seed has 12 or 24 words only after the word 11"""

from krux.display import DEFAULT_PADDING, FONT_HEIGHT
from krux.pages import ESC_KEY, Menu

LENGTH_INFO = "You can stop at 12 words or go on to 24."
COIN_INFO = "The last word takes a coin."


def _menu(page, header, items):
    page.ctx.display.clear()
    lines = page.ctx.display.draw_hcentered_text(header)
    offset = DEFAULT_PADDING + (lines + 1) * FONT_HEIGHT
    _, status = Menu(
        page.ctx, items, offset=offset, back_status=lambda: None
    ).run_loop()
    page.ctx.display.clear()
    return status


def choose_length(page):
    """Returns 12 or 24, or None to go back to what was entered last"""
    return _menu(
        page,
        "11 words are done.\n7 flips make word 12.",
        [("Calculate word 12", lambda: 12), ("Continue to 24 words", lambda: 24)],
    )


def leave_long_seed(page):
    """For who leaves on the way to 24 words: returns 12 to finish with the first ones,
    ESC_KEY to leave, or None to go on"""
    status = _menu(
        page,
        "Leave the 24 words?",
        [
            ("Finish with 12 words", lambda: 12),
            ("Discard this seed", lambda: ESC_KEY),
        ],
    )
    if status == ESC_KEY:
        return page.esc_prompt()
    return status
