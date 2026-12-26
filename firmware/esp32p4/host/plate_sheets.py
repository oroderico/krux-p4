"""Makes A4 sheets with pictures of backup plates, to try their scanning on a
board without having the metal ones: plate_sheets.py folder"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from plate_art import WORDS_12, WORDS_24, draw_plate

DPI = 200
A4 = round(210 / 25.4 * DPI), round(297 / 25.4 * DPI)
PLATE_HEIGHT = round(110 / 25.4 * DPI)
FRAME = round(28 / 25.4 * DPI)  # dark, or Krux does not tell plate from paper

SHEETS = (
    ("1-tinyseed", "Tinyseed, 12 words", "tinyseed", WORDS_12, 0),
    ("2-onekey", "OneKey KeyTag, 12 words", "onekey", WORDS_12, 0),
    ("3-binary-grid", "Binary Grid, 12 words", "grid", WORDS_12, 0),
    ("4-tinyseed-24-a", "Tinyseed, 24 words: 1 to 12", "tinyseed", WORDS_24[:12], 0),
    ("5-tinyseed-24-b", "Tinyseed, 24 words: 13 to 24", "tinyseed", WORDS_24[12:], 1),
)


def sheet(title, kind, words, side):
    """One page: title, plate in its frame, and the words it holds"""
    page = Image.new("L", A4, 255)
    draw = ImageDraw.Draw(page)
    art = draw_plate(kind, words, side, metal=255, line=205, hole=0, dot=0.49)
    art = Image.fromarray(art.astype(np.uint8))
    width = round(PLATE_HEIGHT * art.width / art.height)
    art = art.resize((width, PLATE_HEIGHT), Image.Resampling.LANCZOS)
    left, top = (A4[0] - width) // 2, 200 + FRAME
    draw.rectangle(
        (left - FRAME, 200, left + width + FRAME, top + PLATE_HEIGHT + FRAME), fill=0
    )
    page.paste(art, (left, top))
    middle = A4[0] // 2
    draw.text((middle, 100), title, 0, ImageFont.load_default(52), "mm")
    first = 13 if side else 1
    listed = ["%d %s" % (first + i, word) for i, word in enumerate(words)]
    text = "\n".join("     ".join(listed[i : i + 4]) for i in range(0, 12, 4))
    text += "\n\nPublic test mnemonic. Never use it with real funds."
    y = top + PLATE_HEIGHT + FRAME + 60
    draw.multiline_text(
        (middle, y), text, 0, ImageFont.load_default(34), "ma", 14, "center"
    )
    return page


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    pages = []
    for name, *content in SHEETS:
        pages.append(sheet(*content))
        pages[-1].save(f"{out}/{name}.png", dpi=(DPI, DPI))
    pages[0].save(
        f"{out}/plates.pdf", save_all=True, append_images=pages[1:], resolution=DPI
    )
