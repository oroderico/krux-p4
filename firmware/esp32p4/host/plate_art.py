"""Draws punched backup plates, with the holes painted black"""

import cv2
import numpy as np
from embit import bip39
from embit.wordlists.bip39 import WORDLIST

# Plates as TinyScanner.binary_grid_settings describes them, seen upright: size,
# margins on the left and top of the grid (one per side of the plate) and size of
# the grid.
PLATES = {
    "tinyseed": ((272, 345), [(44, 66), (41, 63)], (210, 240)),
    "onekey": ((335, 360), [(67, 70)], (240, 240)),
    "grid": ((280, 280), [(20, 20), (20, 20)], (240, 240)),
}
ZOOM = 6  # pixels for each unit above

# Known to everyone: never for real funds
WORDS_12 = bip39.mnemonic_from_bytes(bytes(range(1, 17))).split()
WORDS_24 = bip39.mnemonic_from_bytes(bytes(range(7, 39))).split()


def draw_plate(kind, words, side=0, metal=185, line=150, hole=20, dot=0.42):
    """A plate seen upright, in shades of grey. The holes have a radius of dot cells"""
    (w, h), margins, grid = PLATES[kind]
    left, top = margins[side]
    art = np.full((h * ZOOM, w * ZOOM), metal, np.float32)
    cell = grid[0] / 12 * ZOOM, grid[1] / 12 * ZOOM
    for row, word in enumerate(words):
        number = WORDLIST.index(word) + 1
        for col in range(12):
            x, y = left * ZOOM + col * cell[0], top * ZOOM + row * cell[1]
            box = [round(v) for v in (x, y, x + cell[0], y + cell[1])]
            cv2.rectangle(art, box[:2], box[2:], line, 3)  # engraved lines
            if number >> (11 - col) & 1:
                center = round(x + cell[0] / 2), round(y + cell[1] / 2)
                cv2.circle(art, center, round(min(cell) * dot), hole, -1)
    return art
