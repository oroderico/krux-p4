"""Writes font_10x20.h, the font of the 2 inch board: Terminus Bold 20x10 (OFL, see
firmware/font/Terminus-OFL.TXT), as Debian's console-setup-linux package has it, plus
the icons of Krux. Krux Lite is in English only.

    make_font.py [Uni2-TerminusBold20x10.psf.gz]"""

import gzip
import struct
import sys
from pathlib import Path

W, H = 10, 20
OTHERS = 0xAB, 0xBB, 0x2026, 0x2588  # quotes, ellipsis, block

# The characters that Krux adds, drawn for this size
ICONS = {
    0x2009: "",  # thin space
    0x20BF: """
..........
..........
..##.##...
..##.##...
.#######..
.##...##..
.##....##.
.##....##.
.##...##..
.#######..
.##...##..
.##....##.
.##....##.
.##....##.
.##...##..
.#######..
..##.##...
..##.##...
..........
..........""",
    0x21B3: """
..........
.####.....
.####.....
.####.....
.####.....
..##......
..##..#...
..##..##..
..#######.
..#######.
..##..##..
..##..#...
..##......
..##..#...
..##..##..
..#######.
..#######.
......##..
......#...
..........""",
    0x229A: """
..........
..........
...####...
..#....#..
.#..##..#.
.#.#..#.#.
#..#..#..#
#.#.##.#.#
#.#.##.#.#
#.#.##.#.#
#.#.##.#.#
#.#.##.#.#
#.#.##.#.#
..#.##.#..
.#..##.#..
...#..#...
..#..#....
....#.....
..........
..........""",
}

here = Path(__file__).resolve().parent
PSF = "/usr/share/consolefonts/Uni2-TerminusBold20x10.psf.gz"


def psf_glyphs(path):
    """The glyphs of a PSF2 font by codepoint, as rows of bits"""
    data = gzip.open(path).read()
    magic, _, start, _, count, size, height, width = struct.unpack("<8I", data[:32])
    assert (magic, height, width) == (0x864AB572, H, W)
    found = {}
    names = data[start + count * size :].split(b"\xff")
    for i in range(count):
        glyph = data[start + i * size :][:size]
        rows = [glyph[y * 2] << 8 | glyph[y * 2 + 1] for y in range(H)]
        for char in names[i].split(b"\xfe")[0].decode():
            found[ord(char)] = [[row >> 15 - x & 1 for x in range(W)] for row in rows]
    return found


def drawn_glyph(text):
    """The rows of bits of a drawing"""
    lines = text.split() if text else ["." * W] * H
    assert [len(line) for line in lines] == [W] * H
    return [[int(char == "#") for char in line] for line in lines]


terminus = psf_glyphs(sys.argv[1] if len(sys.argv) > 1 else PSF)
glyphs = {c: terminus[c] for c in (*range(0x20, 0x7F), *OTHERS)}
glyphs.update({c: drawn_glyph(icon) for c, icon in ICONS.items()})

out = [
    "// Made by make_font.py from Terminus Font. Copyright (C) 2020 Dimitar Toshkov Zhekov,",
    "// licensed under the SIL Open Font License, Version 1.1",
    "#include <stdint.h>",
    "",
    "static uint8_t unicode[] = {",
    "0x%02X,0x%02X," % divmod(len(glyphs), 256),
]
for c, rows in sorted(glyphs.items()):
    bits = [int("".join(map(str, row)).ljust(16, "0"), 2) for row in rows]
    columns = [b >> 8 for b in bits] + [b & 255 for b in bits]
    out.append("0x%02X,0x%02X," % divmod(c, 256))
    out.append("".join("0x%02X," % b for b in columns))
out.append("""};

// No wide glyphs
static uint8_t unicode_wide[] = { 0, 0 };

struct {
    uint8_t width, high, index, source;
    void *this;
} font_config = { %d, %d, Unicode, BuildIn, unicode }, font_config_wide = {
    %d, %d, Unicode, BuildIn, unicode_wide
};""" % (W, H, H, H))
(here / "font_10x20.h").write_text("\n".join(out) + "\n", encoding="utf-8")
