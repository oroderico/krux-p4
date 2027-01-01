"""Works out again, without the code of Krux, embit or libsecp256k1, what crypto.py wrote
down. The nonces are the ones of RFC 6979 and BIP340, so none is repeated for another
message, and a signature has no room to carry anything out."""

import hashlib
import hmac
import json
import sys
from concurrent.futures import ProcessPoolExecutor

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)


def add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        s = 3 * a[0] * a[0] * pow(2 * a[1], -1, P)
    else:
        s = (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (s * s - a[0] - b[0]) % P
    return x, (s * (a[0] - x) - a[1]) % P


def mul(k):
    r, a = None, G
    while k:
        if k & 1:
            r = add(r, a)
        a, k = add(a, a), k >> 1
    return r


def rfc6979(secret, message, extra=b""):
    v, k = b"\1" * 32, b"\0" * 32
    for sep in (b"\0", b"\1"):
        k = hmac.digest(k, v + sep + secret + message + extra, "sha256")
        v = hmac.digest(k, v, "sha256")
    return int.from_bytes(hmac.digest(k, v, "sha256"), "big")


def der(r, s):
    body = b""
    for n in (r, s):
        n = n.to_bytes(n.bit_length() // 8 + 1, "big")
        body += b"\2" + bytes([len(n)]) + n
    return b"\x30" + bytes([len(body)]) + body


def ecdsa(secret, message):
    d, e, counter = int.from_bytes(secret, "big"), int.from_bytes(message, "big"), 0
    while True:
        # Tries again until r is short, as Bitcoin Core does
        k = rfc6979(secret, message, counter.to_bytes(32, "little") if counter else b"")
        r = mul(k)[0] % N
        s = pow(k, -1, N) * (e + r * d) % N
        sig = der(r, min(s, N - s))
        if len(sig) <= 70:
            return sig, k
        counter += 1


def tagged(tag, data):
    tag = hashlib.sha256(tag).digest()
    return hashlib.sha256(tag + tag + data).digest()


def schnorr(secret, message):
    d = int.from_bytes(secret, "big")
    x, y = mul(d)
    d = N - d if y & 1 else d
    x = x.to_bytes(32, "big")
    masked = d ^ int.from_bytes(tagged(b"BIP0340/aux", bytes(32)), "big")
    k = tagged(b"BIP0340/nonce", masked.to_bytes(32, "big") + x + message)
    k = int.from_bytes(k, "big") % N
    r, y = mul(k)
    k = N - k if y & 1 else k
    r = r.to_bytes(32, "big")
    e = int.from_bytes(tagged(b"BIP0340/challenge", r + x + message), "big")
    return r + ((k + e * d) % N).to_bytes(32, "big"), k


def bip39(bits):
    data = int(bits, 2).to_bytes(len(bits) // 8, "big")
    bits += format(hashlib.sha256(data).digest()[0], "08b")[: len(bits) // 32]
    return [WORDS[int(bits[i : i + 11], 2)] for i in range(0, len(bits), 11)]


def check(line):
    kind, values = line.split(" ", 1)
    values = json.loads(values)
    if kind in ("ECDSA", "SCHNORR"):
        secret, message, sig = map(bytes.fromhex, values)
        good, k = (ecdsa if kind == "ECDSA" else schnorr)(secret, message)
        return kind, good == sig, k
    if kind == "SEED":
        is_d6, length, given, words = values
        per_word, full = (6 if is_d6 else 11), length - 1
        bits = ""
        for i in range(full):
            word = given[i * per_word : (i + 1) * per_word]
            if is_d6:
                bits += "".join(format(int(face) - 1, "02b") for face in word)[:11]
            else:
                bits += "".join("1" if side == "Heads" else "0" for side in word)
        last = given[full * per_word :]
        bits += "".join("1" if side == "Heads" else "0" for side in last)
        good = len(last) == (7 if length == 12 else 3) and words.split() == bip39(bits)
        return (
            "%s, %s, %d words" % (kind, "D6" if is_d6 else "coins", length),
            good,
            bits,
        )
    if kind == "LAST":
        words, flips, last = values
        bits = "".join(format(WORDS.index(w), "011b") for w in words)
        bits += "".join("1" if side == "Heads" else "0" for side in flips)
        return kind, bip39(bits)[-1] == last, bits
    return None


def setup(words):
    global WORDS
    WORDS = words


if __name__ == "__main__":
    # The list itself against its known hash, from the BIP39 repository
    words = open(sys.argv[1]).read().split()
    digest = hashlib.sha256(("\n".join(words) + "\n").encode()).hexdigest()
    assert digest == "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"
    lines = [l for p in sys.argv[2:] for l in open(p, errors="replace")]
    for line in lines:
        if line.startswith("KEF "):
            print(
                "KEF: %d changed codes, %d right ones, %d opened, %d of them with the "
                "right words, by version %s" % tuple(json.loads(line[4:]))
            )
    kinds = ("ECDSA ", "SCHNORR ", "SEED ", "LAST ")
    totals, secrets, ones = {}, {}, [0, 0]
    with ProcessPoolExecutor(6, initializer=setup, initargs=(words,)) as pool:
        for kind, good, secret in pool.map(
            check, [l for l in lines if l.startswith(kinds)], chunksize=50
        ):
            count = totals.setdefault(kind, [0, 0])
            count[0] += 1
            count[1] += not good
            secrets.setdefault(kind, set()).add(secret)
            if kind.startswith("SEED"):
                ones[0] += secret.count("1")
                ones[1] += len(secret)
    for kind, (count, bad) in sorted(totals.items()):
        print(
            "%s: %d, %d different from ours, %d repeated"
            % (kind, count, bad, count - len(secrets[kind]))
        )
    print("ones among the bits of the new seeds: %.4f" % (ones[0] / ones[1]))
