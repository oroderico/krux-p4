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

"""New mnemonic from coins or a D6, one word at a time and with no hash in between, so that
each word can be checked by hand. These are the rules of Origo
(https://github.com/oroderico/origo): the same flips and rolls give the same words there.
"""

from embit.bip39 import mnemonic_from_bytes
from embit.wordlists.bip39 import WORDLIST
from krux.display import BOTTOM_PROMPT_LINE, DEFAULT_PADDING, FONT_HEIGHT, lcd
from krux.input import (
    BUTTON_ENTER,
    BUTTON_PAGE,
    BUTTON_PAGE_PREV,
    BUTTON_TOUCH,
    FAST_BACKWARD,
    FAST_FORWARD,
)
from krux.key import Key
from krux.krux_settings import t
from krux.pages import ESC_KEY, Page
from krux.pages.new_mnemonic.seed_length import (
    COIN_INFO,
    LENGTH_INFO,
    choose_length,
    leave_long_seed,
)
from krux.themes import theme

WORD_BITS = 11
COIN_BITS = {"Heads": "1", "Tails": "0"}
# Four faces are two bits each, with none more likely than another. Five and six are
# rolled again.
D6_BITS = {"1": "00", "2": "01", "3": "10", "4": "11"}

UNDO = ""
PAD_TOP = DEFAULT_PADDING + 3 * FONT_HEIGHT
BAR_HEIGHT = 5 * FONT_HEIGHT // 2


class WordByWord(Page):
    """Asks for the flips or rolls of each word, and then for the flips that are missing"""

    def __init__(self, ctx, is_d6=False):
        super().__init__(ctx, None)
        self.is_d6 = is_d6
        self.per_word = 6 if is_d6 else WORD_BITS
        self.entries = []
        self.num_words = None  # until there are 11 of them
        self.ask_at = 11 * self.per_word
        self.cursor = 0

    @property
    def full_words(self):
        """The words made only of flips or rolls: all but the last one"""
        return 23 if self.num_words == 24 else 11

    @property
    def last_flips(self):
        """Coin flips of the last word. The rest of it is the checksum"""
        return 3 if self.num_words == 24 else 7

    @property
    def needed(self):
        """How many entries make the seed"""
        return self.full_words * self.per_word + self.last_flips

    def _word_entries(self, index):
        start = index * self.per_word
        size = self.per_word if index < self.full_words else self.last_flips
        return self.entries[start : start + size]

    def _uses_coins(self, index):
        return not self.is_d6 or index == self.full_words

    def _bits(self, index):
        """The bits of one word, or of the part of it that there is"""
        table = COIN_BITS if self._uses_coins(index) else D6_BITS
        # The last roll of a word is two bits, and only the first one is needed
        return "".join(table[e] for e in self._word_entries(index))[:WORD_BITS]

    def _show(self, index):
        """How a word is written: the bits of the coins, or the faces of the die"""
        if self._uses_coins(index):
            return self._bits(index)
        return "".join(self._word_entries(index))

    def _entropy(self):
        bits = "".join(self._bits(i) for i in range(self.full_words + 1))
        return int(bits, 2).to_bytes(len(bits) // 8, "big")

    def _draw_pad(self, keys, x_map, y_map):
        """Draws the keys. Each one has a caption, a second line or none, and a color"""
        display = self.ctx.display
        for i, (caption, detail, color) in enumerate(keys):
            x, y = x_map[i % 2], y_map[i // 2]
            width, height = x_map[1], y_map[i // 2 + 1] - y
            selected = self.ctx.input.buttons_active and i == self.cursor
            display.outline(
                x + 1,
                y + 1,
                width - 3,
                height - 3,
                theme.fg_color if selected else theme.frame_color,
            )
            y += (height - FONT_HEIGHT * (3 if detail else 1)) // 2
            for text, text_color in ((caption, color), (detail, theme.highlight_color)):
                text_x = x + (width - lcd.string_width_px(text)) // 2
                display.draw_string(text_x, y, text, text_color)
                y += 2 * FONT_HEIGHT

    def _capture(self, title, entered, note, coins):
        """One entry. Returns it, UNDO, or ESC_KEY"""
        display = self.ctx.display
        entries = ["Heads", "Tails"] if coins else ["1", "2", "3", "4"]
        keys = [
            (entry, COIN_BITS[entry] if coins else "", theme.fg_color)
            for entry in entries
        ]
        keys += [(t("Esc"), "", theme.no_esc_color), ("<", "", theme.del_color)]
        values = entries + [ESC_KEY, UNDO]
        bar = display.height() - BAR_HEIGHT
        x_map = [0, display.width() // 2, display.width()]
        y_map = [PAD_TOP, bar, display.height()]
        if not coins:
            y_map.insert(1, (PAD_TOP + bar) // 2)
        self.cursor = min(self.cursor, len(keys) - 1)

        display.clear()
        display.draw_hcentered_text(title, color=theme.highlight_color)
        display.draw_hcentered_text(entered, DEFAULT_PADDING + FONT_HEIGHT)
        display.draw_hcentered_text(
            note, DEFAULT_PADDING + 2 * FONT_HEIGHT, theme.disabled_color
        )
        self.ctx.input.touch.set_regions(x_map, y_map)
        try:
            while True:
                self._draw_pad(keys, x_map, y_map)
                btn = self.ctx.input.wait_for_fastnav_button()
                if btn == BUTTON_TOUCH:
                    index = self.ctx.input.touch.current_index()
                    if index < len(values):
                        return values[index]
                elif btn == BUTTON_ENTER:
                    return values[self.cursor]
                elif btn in (BUTTON_PAGE, FAST_FORWARD):
                    self.cursor = (self.cursor + 1) % len(keys)
                elif btn in (BUTTON_PAGE_PREV, FAST_BACKWARD):
                    self.cursor = (self.cursor - 1) % len(keys)
        finally:
            self.ctx.input.touch.clear_regions()

    def _next_entry(self):
        """Asks for the entry that comes after the ones there are"""
        count = len(self.entries)
        index = min(count // self.per_word, self.full_words)
        coins = self._uses_coins(index)
        is_last = index == self.full_words
        size = self.last_flips if is_last else self.per_word
        done = count - index * self.per_word
        word = "Word %d/%d" % (index + 1, self.full_words)
        if is_last:
            word = "Last word"
        if coins:
            total = 256 if self.num_words == 24 else 128
            note = "%d/%d bits" % (index * WORD_BITS + done, total)
        else:
            note = "5 or 6: roll again"
        return self._capture(
            "%s, %s %d/%d" % (word, "flip" if coins else "roll", done + 1, size),
            self._show(index) + "_" * (size - done),
            note,
            coins,
        )

    def _confirm_word(self, index):
        number = int(self._bits(index), 2)
        self.ctx.display.clear()
        return self.prompt(
            "Word %d/%d\n\n%s\n\n%d: %s\n\n"
            % (
                index + 1,
                self.full_words,
                self._show(index),
                number + 1,
                WORDLIST[number],
            ),
            self.ctx.display.height() // 2,
        )

    def _review(self):
        """Lists the words with what made them, to compare with the paper"""
        words = mnemonic_from_bytes(self._entropy()).split()
        per_page = BOTTOM_PROMPT_LINE // FONT_HEIGHT
        for start in range(0, len(words), per_page):
            self.ctx.display.clear()
            for i in range(start, min(start + per_page, len(words))):
                self.ctx.display.draw_string(
                    0,
                    (i - start) * FONT_HEIGHT,
                    "%2d %s %s" % (i + 1, self._show(i), words[i]),
                )
            if start + per_page < len(words):
                self.ctx.display.draw_hcentered_text(
                    "Touch for the rest",
                    BOTTOM_PROMPT_LINE + FONT_HEIGHT,
                    theme.highlight_color,
                )
                self.ctx.input.wait_for_button()
        return self.prompt("Same as on paper?", BOTTOM_PROMPT_LINE)

    def _undo(self):
        if self.num_words and len(self.entries) == self.ask_at:
            self.num_words = None  # Asks for the length again
        elif self.entries:
            self.entries.pop()

    def _leaves(self):
        """What to do after Esc. Returns if the user really leaves"""
        if self.num_words == 24 and len(self.entries) >= self.ask_at:
            answer = leave_long_seed(self)
            if answer == 12:
                self.num_words = 12
                del self.entries[self.ask_at :]
            return answer == ESC_KEY
        return self.esc_prompt() == ESC_KEY

    def last_word(self, words):
        """Asks for the flips that choose, among the valid ones, the last word of 11 or 23
        others. Returns it, UNDO to go back to them, ESC_KEY to leave, or 12 to finish with
        the first ones"""
        self.num_words = len(words) + 1
        flips = ""
        while len(flips) < self.last_flips:
            entry = self._capture(
                "Last word, flip %d/%d" % (len(flips) + 1, self.last_flips),
                flips + "_" * (self.last_flips - len(flips)),
                "+ checksum",
                True,
            )
            if entry == ESC_KEY:
                is_long = self.num_words == 24
                answer = leave_long_seed(self) if is_long else self.esc_prompt()
                if answer:
                    return answer
            elif entry != UNDO:
                flips += COIN_BITS[entry]
            elif flips:
                flips = flips[:-1]
            else:
                return UNDO
        return Key.get_final_word_candidates(words)[int(flips, 2)]

    def new_key(self):
        """Returns the 16 or 32 bytes of a new mnemonic, or None if the user leaves"""
        if self.is_d6:
            text = "Roll a D6 6 times for each word. Only 1 to 4 count: roll 5 and 6 again."
            text += "\n\n" + COIN_INFO
        else:
            text = "Flip a coin 11 times for each word.\n\nHeads is 1 and tails is 0."
        self.ctx.display.clear()
        self.ctx.display.draw_hcentered_text(text + "\n\n" + LENGTH_INFO)
        if not self.prompt(t("Proceed?"), BOTTOM_PROMPT_LINE):
            return None

        while True:
            count = len(self.entries)
            if count == self.ask_at and not self.num_words:
                self.num_words = choose_length(self)
                if not self.num_words:
                    self.entries.pop()
                continue
            if count == self.needed:
                if self._review():
                    return self._entropy()
                # The last flip again, and "<" from there to the others
                self.entries.pop()
                continue
            entry = self._next_entry()
            if entry == ESC_KEY:
                if self._leaves():
                    return None
                continue
            if entry == UNDO:
                self._undo()
                continue
            self.entries.append(entry)
            index, rest = divmod(count + 1, self.per_word)
            if rest == 0 and index <= self.full_words:
                if not self._confirm_word(index - 1):
                    del self.entries[-self.per_word :]
