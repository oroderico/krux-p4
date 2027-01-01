"""Checks what sign_psbts.py wrote down, without the code of Krux and without a Bitcoin
library for what matters: the transaction, the hash to sign and the signatures are worked
out here. What was signed must be what the screens showed."""

import hashlib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from embit import bip32, bip39, script

ROOT = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("abandon " * 11 + "about"))
P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)
B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def sha(b):
    return hashlib.sha256(b).digest()


def tagged(tag, b):
    return sha(sha(tag) * 2 + b)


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


def mul(k, a):
    r = None
    while k:
        if k & 1:
            r = add(r, a)
        a, k = add(a, a), k >> 1
    return r


def lift(x, odd):
    y = pow(x**3 + 7, (P + 1) // 4, P)
    return x, y if y & 1 == odd else P - y


def ecdsa_ok(sec, h, der):
    n = der[3]
    r, s = int.from_bytes(der[4 : 4 + n], "big"), int.from_bytes(der[6 + n :], "big")
    if not (0 < r < N and 0 < s <= N // 2):
        return False
    w, pub = pow(s, -1, N), lift(int.from_bytes(sec[1:], "big"), sec[0] & 1)
    e = int.from_bytes(h, "big")
    q = add(mul(e * w % N, G), mul(r * w % N, pub))
    return q is not None and q[0] % N == r


def schnorr_ok(x, h, sig):
    r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    e = int.from_bytes(tagged(b"BIP0340/challenge", sig[:32] + x + h), "big") % N
    q = add(mul(s, G), mul(N - e, lift(int.from_bytes(x, "big"), 0)))
    return q is not None and q[1] % 2 == 0 and q[0] == r


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, n):
        assert self.at + n <= len(self.data), "short"
        self.at += n
        return self.data[self.at - n : self.at]

    def number(self):
        n = self.take(1)[0]
        return n if n < 0xFD else int.from_bytes(self.take(2 << (n - 0xFD)), "little")

    def blob(self):
        return self.take(self.number())


def parse_tx(data):
    r = Reader(data)
    version = r.take(4)
    count = r.number()
    if count == 0:
        assert r.take(1) == b"\1"
        count = r.number()
    vin = []
    for _ in range(count):
        out = r.take(36)
        r.blob()
        vin.append((out, r.take(4)))
    vout = [(int.from_bytes(r.take(8), "little"), r.blob()) for _ in range(r.number())]
    # The witness of a previous transaction does not matter here
    return version, vin, vout, r.data[-4:]


def parse_psbt(data):
    r = Reader(data)
    assert r.take(5) == b"psbt\xff"
    maps = []
    while r.at < len(data):
        fields = {}
        while (k := r.blob()) != b"":
            fields[k] = r.blob()
        maps.append(fields)
    tx = parse_tx(maps[0][b"\0"])
    n = len(tx[1])
    return tx, maps[1 : 1 + n], maps[1 + n :]


def pack(out):
    return out[0].to_bytes(8, "little") + bytes([len(out[1])]) + out[1]


def address(spk):
    """The bech32 address, on testnet, of a witness program"""
    version = spk[0] - 0x50 if spk[0] else 0
    data = [version]
    acc = bits = 0
    for b in spk[2:]:
        acc, bits = acc << 8 | b, bits + 8
        while bits >= 5:
            bits -= 5
            data.append(acc >> bits & 31)
    if bits:
        data.append(acc << 5 - bits & 31)
    chk = 1
    for v in [3, 3, 0, 20, 2] + data + [0] * 6:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i, g in enumerate(
            (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
        ):
            chk ^= g if top >> i & 1 else 0
    chk ^= 0x2BC830A3 if version else 1
    return "tb1" + "".join(
        B32[d] for d in data + [chk >> 5 * (5 - i) & 31 for i in range(6)]
    )


def ours(path, name):
    """The address of the example wallet at branch/index. Only this uses a library"""
    account = "m/86h/1h/0h/" if "taproot" in name else "m/84h/1h/0h/"
    make = script.p2tr if "taproot" in name else script.p2wpkh
    return address(make(ROOT.derive(account + path).key.get_public_key()).data)


def check(case):
    """What is wrong with something that was signed"""
    if not case["signed"]:
        return []
    _, asked, _ = parse_psbt(bytes.fromhex(case["given"]))
    (version, vin, vout, locktime), ins, _ = parse_psbt(bytes.fromhex(case["signed"]))
    wrong = []
    coins = []
    for given, (outpoint, _) in zip(asked, vin):
        coin = None
        if b"\1" in given:
            coin = Reader(given[b"\1"])
            coin = int.from_bytes(coin.take(8), "little"), coin.blob()
        if b"\0" in given:
            previous = parse_tx(given[b"\0"])[2]
            real = previous[int.from_bytes(outpoint[32:], "little")]
            if coin and coin != real:
                wrong.append("signed with two amounts for one input")
            coin = real
        coins.append(coin)

    # Every output was shown, with its amount, and nothing else was
    shown = []
    for screen in case["screens"][1:]:
        parts = screen.split("\n\n")
        value = int(re.sub(r"\D", "", parts[2].replace("\u20bf", "")))
        shown.append((value, "".join(parts[1].split()), parts[0].split(". ")[1]))
    real = sorted((v, address(s)) for v, s in vout)
    if sorted(s[:2] for s in shown) != real:
        wrong.append("screens %s, transaction %s" % (shown, real))
    for _, addr, label in shown:
        kind, _, path = label.partition(": ")
        if kind != "Spend" and addr != ours(path, case["name"]):
            wrong.append("%s is not ours, and was shown as %s" % (addr, label))
    total = int(re.sub(r"\D", "", case["screens"][0].split("\n")[0].split(":")[1]))
    if total != sum(c[0] for c in coins):
        wrong.append("inputs shown %d, real %d" % (total, sum(c[0] for c in coins)))

    signatures = 0
    for i, (fields, (outpoint, sequence), coin) in enumerate(zip(ins, vin, coins)):
        # What came in as a signature and only goes back is not from Krux Lite
        fields = {k: v for k, v in fields.items() if asked[i].get(k) != v}
        value = coin[0].to_bytes(8, "little")
        for k, sig in fields.items():
            if k[0] == 2:
                pub, flag = k[1:], sig[-1]
                h160 = coin[1][2:]
                code = b"\x19\x76\xa9\x14" + h160 + b"\x88\xac"
                pre = version + sha(sha(b"".join(v[0] for v in vin)))
                pre += sha(sha(b"".join(v[1] for v in vin))) + outpoint + code + value
                pre += sequence + sha(sha(b"".join(map(pack, vout)))) + locktime
                h = sha(sha(pre + flag.to_bytes(4, "little")))
                # With the wrong first byte the coins cannot be spent, and nothing else
                other = bytes([pub[0] ^ 1]) + pub[1:]
                good = flag == 1 and any(ecdsa_ok(p, h, sig[:-1]) for p in (pub, other))
            elif k == b"\x13":
                flag = sig[64] if len(sig) == 65 else 0
                msg = bytes([0, flag]) + version + locktime
                msg += sha(b"".join(v[0] for v in vin))
                msg += sha(b"".join(c[0].to_bytes(8, "little") for c in coins))
                msg += sha(b"".join(bytes([len(c[1])]) + c[1] for c in coins))
                msg += sha(b"".join(v[1] for v in vin)) + sha(b"".join(map(pack, vout)))
                h = tagged(b"TapSighash", msg + b"\0" + i.to_bytes(4, "little"))
                good = flag in (0, 1) and schnorr_ok(coin[1][2:], h, sig[:64])
            else:
                continue
            signatures += 1
            if not good:
                wrong.append(
                    "signature of input %d is not valid for this transaction" % i
                )
    if not signatures and not case["name"].startswith("the same input"):
        wrong.append("no signature")
    return wrong


def main():
    expected = {c["name"]: c["expect"] for c in json.load(open(sys.argv[1]))}
    lines = [l for path in sys.argv[2:] for l in open(path, errors="replace")]
    bad = signed = 0
    damaged = [l.strip() for l in lines if l.startswith("PLAYED")]
    cases = [json.loads(line[5:]) for line in lines if line.startswith("CASE ")]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(check, cases, chunksize=100))
    for case, wrong in zip(cases, results):
        signed += bool(case["signed"])
        bad += bool(wrong)
        if damaged and not wrong:
            continue
        what = "REFUSED " + case["error"] if case["error"] else "SIGNED"
        for said in case["said"]:
            what += " | asked: " + " ".join(said.split())
        print("%-52s [%s] %s" % (case["name"], expected[case["name"]], what))
        for text in wrong:
            print("    WRONG:", text)
    for line in damaged:
        print(line)
    print("%d signed, %d of them wrong" % (signed, bad))


main()
