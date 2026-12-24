"""Writes what the crypto self test compares with, computed on the PC:

make_vectors.py <folder>     output: selftest_vectors.py

hashlib and pycryptodome provide hashes and AES, embit's own tests the official
vectors of BIP39 and BIP32, and embit on CPython the signatures."""

import hashlib
import hmac
import json
import os
import random
import sys

from Crypto.Cipher import AES
from embit import bip32, bip39, script
from embit.psbt import PSBT, DerivationPath
from embit.transaction import Transaction, TransactionInput, TransactionOutput

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "../../../vendor/embit/tests"))
from tests.test_bip32 import DERIVE_VECTORS
from tests.test_bip39 import VECTORS as BIP39_VECTORS

random.seed(1)
r = random.randbytes
v = []
for n in (0, 1, 55, 56, 63, 64, 65, 127, 128, 129, 1000, 5000):
    d = r(n)
    k = r(n % 131)
    v.append(
        [
            "hash",
            d.hex(),
            k.hex(),
            hashlib.sha256(d).hexdigest(),
            hashlib.sha512(d).hexdigest(),
            hashlib.new("ripemd160", d).hexdigest(),
            hmac.new(k, d, "sha512").hexdigest(),
            hmac.new(k, d, "sha256").hexdigest(),
        ]
    )
for i in range(8):
    p, s = r(i * 20), r(i * 9 + 1)
    n = random.randint(1, 3000)
    v.append(
        [
            "kdf",
            p.hex(),
            s.hex(),
            n,
            hashlib.pbkdf2_hmac("sha512", p, s, n).hex(),
            hashlib.pbkdf2_hmac("sha256", p, s, n).hex(),
        ]
    )
for ks in (16, 32):
    for n in (1, 15, 16, 17, 64, 333, 4096):
        k, d, iv, nonce = r(ks), r(n), r(16), r(12)
        b = d + bytes(-n % 16)
        g = AES.new(k, AES.MODE_GCM, nonce, mac_len=4)
        gc = g.encrypt(d)
        tag = g.digest()
        v.append(
            [
                "aes",
                k.hex(),
                iv.hex(),
                nonce.hex(),
                d.hex(),
                AES.new(k, AES.MODE_ECB).encrypt(b).hex(),
                AES.new(k, AES.MODE_CBC, iv).encrypt(b).hex(),
                AES.new(k, AES.MODE_CTR, nonce=nonce).encrypt(d).hex(),
                gc.hex(),
                tag.hex(),
            ]
        )

for entropy, words, seed, xprv in BIP39_VECTORS:
    v.append(["bip39", entropy, words, seed, xprv])
for seed, path, xprv, xpub in DERIVE_VECTORS:
    v.append(["bip32", seed, path, xprv, xpub])


def signed(kind):
    """A PSBT with two inputs, and the signatures a device must add to it"""
    root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(words12))
    make = {"p2wpkh": script.p2wpkh, "p2tr": script.p2tr}[kind]
    account = {"p2wpkh": "m/84h/0h/0h", "p2tr": "m/86h/0h/0h"}[kind]
    paths = ["%s/0/%d" % (account, i) for i in range(2)]
    keys = [root.derive(p).to_public().key for p in paths]
    psbt = PSBT(
        Transaction(
            vin=[TransactionInput(bytes([i + 1]) * 32, i) for i in range(2)],
            vout=[TransactionOutput(199000, make(keys[0]))],
        )
    )
    for inp, key, path in zip(psbt.inputs, keys, paths):
        origin = DerivationPath(root.my_fingerprint, bip32.parse_path(path))
        inp.witness_utxo = TransactionOutput(100000, make(key))
        if kind == "p2tr":
            inp.taproot_bip32_derivations[key] = ([], origin)
            inp.taproot_internal_key = key
        else:
            inp.bip32_derivations[key] = origin
    unsigned = psbt.serialize().hex()
    assert psbt.sign_with(root) == 2
    return ["psbt", kind, words12, unsigned, psbt.serialize().hex()]


words12 = " ".join(["abandon"] * 11 + ["about"])
v += [signed("p2wpkh"), signed("p2tr")]

with open(os.path.join(sys.argv[1], "selftest_vectors.py"), "w") as f:
    f.write("VECTORS = " + json.dumps(v, separators=(",", ":")) + "\n")
