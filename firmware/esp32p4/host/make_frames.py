"""Draws what the fake camera sees (800x800 RGB565 frames, see camera_hw.h):
QR codes made by Krux itself and metal backup plates, photographed at an angle,
out of focus, with noise and uneven light.
OUT=build/host-out make_frames.py path/to/micropython"""

import hashlib
import json
import os
import subprocess
import sys

import cv2
import numpy as np
from Crypto.Cipher import AES
from plate_art import WORDS_12, WORDS_24, draw_plate

SIZE = 800
# What the camera of the board gives: the middle of the picture, on some
VIEW_W, VIEW_H = (480, 640) if os.environ.get("BOARD") == "wave_s3_2" else (SIZE, SIZE)
out = os.environ["OUT"]
rng = np.random.default_rng(1)

# Runs in the firmware: prints the modules of each code
DUMP = """
import json, sys
from binascii import a2b_base64, b2a_base64, hexlify, unhexlify
import qrcode
from krux.baseconv import base_encode
from krux.qr import to_qr_codes, FORMAT_NONE, FORMAT_PMOFN, FORMAT_UR

from uUR import UR, Types

psbt = unhexlify(%r)
sealed = unhexlify(%r)
codes = {"seed": [qrcode.encode("%s")], "seedqr": [qrcode.encode("0000" * 11 + "0003")], "compact": [qrcode.encode(bytes(16))],
    "encrypted": [qrcode.encode(base_encode(sealed, 43))],
    "binary": [qrcode.encode(bytes(range(240, 256)))]}
def parts(data, fmt, width):
    found, total = [], None
    for code, count in to_qr_codes(data, width, fmt):
        found.append(bytes(code))
        if len(found) >= count + (3 if fmt == FORMAT_UR else 0):
            return found
codes["psbt_pmofn"] = parts(b2a_base64(psbt).strip().decode(), FORMAT_PMOFN, 60)
codes["psbt_ur"] = parts(UR(Types.CRYPTO_PSBT_TYPE, Types.psbt_to_cbor(psbt)), FORMAT_UR, 200)
print(json.dumps({k: [hexlify(c).decode() for c in v] for k, v in codes.items()}))
"""


def modules(packed):
    """The bitmap of a code, True where dark"""
    bits = np.unpackbits(np.frombuffer(packed, np.uint8), bitorder="little")
    side = int(len(bits) ** 0.5)
    return bits[: side * side].reshape(side, side).astype(bool)


def photo(code, width=330, tilt=14, blur=1.0, noise=6, angle=8):
    """A code shown on a grey surface, as RGB565 pixels"""
    paper = np.pad(np.where(code, 25, 225).astype(np.float32), 4, constant_values=225)
    n = len(paper)
    turn = np.deg2rad(angle)
    square = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * width / 2
    rotation = np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
    corners = square @ rotation.T + SIZE / 2 + rng.uniform(-tilt, tilt, (4, 2))
    big = cv2.resize(paper, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    to_photo = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [n * 8, 0], [n * 8, n * 8], [0, n * 8]]),
        np.float32(corners),
    )
    scene = np.full((SIZE, SIZE), 110, np.float32)
    cv2.warpPerspective(
        big, to_photo, (SIZE, SIZE), scene, cv2.INTER_AREA, cv2.BORDER_TRANSPARENT
    )
    light = np.linspace(0.65, 1.05, SIZE, dtype=np.float32)
    scene = cv2.GaussianBlur(scene * light, (0, 0), blur)
    scene = np.repeat(scene[:, :, None], 3, 2) * [1.0, 0.97, 0.9]
    return pack(scene + rng.normal(0, noise, scene.shape))


def pack(rgb):
    """RGB888 to little endian RGB565"""
    r, g, b = np.clip(rgb, 0, 255).astype(np.uint16).transpose(2, 0, 1)
    return (r >> 3 << 11 | g >> 2 << 5 | b >> 3).astype("<u2")


def save(name, frames):
    with open(f"{out}/{name}.rgb565", "wb") as f:
        for frame in frames:
            top, left = (SIZE - VIEW_H) // 2, (SIZE - VIEW_W) // 2
            f.write(frame[top : top + VIEW_H, left : left + VIEW_W].tobytes())


def encrypted_seed():
    """The seed abandon ... about in an encrypted QR code of Krux (KEF, version AES-GCM),
    made without the code of Krux. The key is "krux" """
    label, iterations = b"73c5da0a", 100000
    key = hashlib.pbkdf2_hmac("sha256", b"krux", label, iterations)
    iv = bytes(range(1, 13))
    cipher = AES.new(key, AES.MODE_GCM, nonce=iv)
    text, tag = cipher.encrypt_and_digest(bytes(16))
    version = 20
    head = bytes([len(label)]) + label + bytes([version])
    return head + (iterations // 10000).to_bytes(3, "big") + iv + text + tag[:4]


with open(out + "/expected.json") as f:
    expected = json.load(f)
words = " ".join(["abandon"] * 11 + ["about"])
run = subprocess.run(
    [
        sys.argv[1],
        "-X",
        "heapsize=16M",
        "-c",
        DUMP % (expected["psbt"], encrypted_seed().hex(), words),
    ],
    capture_output=True,
    text=True,
    check=False,
)
if run.returncode:
    sys.exit(run.stdout + run.stderr)
codes = {
    name: [modules(bytes.fromhex(c)) for c in found]
    for name, found in json.loads(run.stdout.splitlines()[-1]).items()
}
for name, found in codes.items():
    print(name, len(found), "x", found[0].shape[0], "modules")

save("seed", [photo(codes["seed"][0])])
save("seedqr", [photo(codes["seedqr"][0])])
save("compact", [photo(codes["compact"][0], width=200)])
save("binary", [photo(codes["binary"][0], width=200)])
save("encrypted", [photo(codes["encrypted"][0])])
save("inverted", [photo(~np.pad(codes["seed"][0], 4))])
save("psbt_pmofn", [photo(c) for c in codes["psbt_pmofn"]])
save("psbt_ur", [photo(c, width=420, blur=0.8) for c in codes["psbt_ur"]])

# Upright view of a scene whose corners differ: red top left, green top right,
# blue bottom left, white bottom right
marks = np.zeros((SIZE, SIZE, 3))
half = SIZE // 2
marks[:half, :half] = [248, 0, 0]
marks[:half, half:] = [0, 252, 0]
marks[half:, :half] = [0, 0, 248]
marks[half:, half:] = [248, 252, 248]
save("marks", [pack(marks)])
save(
    "colourful",
    [pack(cv2.GaussianBlur(rng.uniform(-200, 455, (SIZE, SIZE, 3)), (0, 0), 1))],
)
save("dark", [pack(np.full((SIZE, SIZE, 3), 20.0))])


def plate(kind, words, side=0, height=270, angle=1.0, blur=0.8, noise=5):
    """A punched plate, with the holes painted black, on a black surface"""
    metal = draw_plate(kind, words, side)
    h, w = metal.shape
    scale = height / h
    move = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    move[:, 2] += SIZE / 2 - np.array([w, h]) / 2
    scene = np.full((SIZE, SIZE), 22, np.float32)
    small = cv2.GaussianBlur(metal, (0, 0), 0.4 / scale)
    cv2.warpAffine(
        small, move, (SIZE, SIZE), scene, cv2.INTER_LINEAR, cv2.BORDER_TRANSPARENT
    )
    light = np.linspace(0.8, 1.1, SIZE, dtype=np.float32)[:, None]
    scene = cv2.GaussianBlur(scene * light, (0, 0), blur)
    scene = np.repeat(scene[:, :, None], 3, 2) * [1.0, 0.98, 0.94]
    return pack(scene + rng.normal(0, noise, scene.shape))


save("tinyseed", [plate("tinyseed", WORDS_12) for _ in range(4)])
save("tinyseed_1", [plate("tinyseed", WORDS_24[:12]) for _ in range(4)])
save("tinyseed_2", [plate("tinyseed", WORDS_24[12:], 1) for _ in range(4)])
save("onekey", [plate("onekey", WORDS_12, height=225, angle=-0.5) for _ in range(4)])
save("grid", [plate("grid", WORDS_12, height=220) for _ in range(4)])
with open(out + "/plates.json", "w") as f:
    json.dump([WORDS_12, WORDS_24], f)
