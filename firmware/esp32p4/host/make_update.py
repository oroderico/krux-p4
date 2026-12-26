"""Makes the firmware files that scripts/update*.py put on the SD card, signed as
the documentation tells, and a flash with a firmware to be replaced:
OUT=build/host-out make_update.py"""

import os
import random
import struct
import subprocess

repo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../..")
out = os.path.join(os.environ["OUT"], "update_files")
os.makedirs(out, exist_ok=True)
random.seed(2)
CURVE_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


BOARD = os.environ.get("BOARD", "wave_35")


def image(device=BOARD, version="26.11.0-p4.2", chip=18, revision=0, size=300001):
    """Something with the header of an ESP32-P4 application"""
    header = struct.pack(
        "<BBBBI4sHBHH5s", 0xE9, 1, 0, 0, 0, b"", chip, 0, revision, 199, b""
    )
    segment = struct.pack("<II", 0, 0)
    text = ("%s %s" % (device, version)).encode()
    desc = struct.pack("<IIII32s", 0xABCD5432, 0, 0, 0, text)
    head = header + segment + desc
    return head + random.randbytes(size - len(head))


def krux(*args):
    subprocess.run([repo + "/krux", *args], cwd=out, check=True, capture_output=True)


def save(name, data, key="privkey.pem", high_s=None):
    """Signs a file. openssl gives a high or a low S by chance"""
    with open(os.path.join(out, name), "wb") as f:
        f.write(data)
    while True:
        krux("sign", name, key)
        with open(os.path.join(out, name + ".sig"), "rb") as f:
            sig = f.read()
        s = int.from_bytes(sig[6 + sig[3] :], "big")
        if high_s in (None, s > CURVE_ORDER // 2):
            break


krux("generate-keypair")
os.rename(out + "/privkey.pem", out + "/other.pem")
krux("generate-keypair")
pubkey = subprocess.run(
    [repo + "/krux", "pem-to-pubkey", "pubkey.pem"],
    cwd=out,
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()
with open(out + "/pubkey.txt", "w") as f:
    f.write(pubkey)

save("good", image(), high_s=True)
save("good_low", image(), high_s=False)
save("other_key", image(), "other.pem")
save("same_version", image(version="26.11.0-p4.1"))
save("older", image(version="26.03.0-p4.9"))
save("beta", image(version="26.11.beta1-p4.9"))
save("other_device", image(device="other"))
save("other_chip", image(chip=9))
save("v3_silicon", image(revision=300))
save("not_firmware", random.randbytes(5000))
save("short", b"\xe9")
save("too_big", image(size=0x600001))

flash = bytearray(b"\xff" * 0x1000000)
current = image(version="26.11.0-p4.1")
flash[0x20000 : 0x20000 + len(current)] = current
with open(out + "/flash.bin", "wb") as f:
    f.write(flash)
