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
"""Runs the crypto code against known answers and shows the result.

build.sh --selftest freezes it, with the vectors from make_vectors.py, in an image
that does only this. It signs with a public test mnemonic, and neither reads nor
writes user data.
"""

import time
from binascii import unhexlify


def check_hash(data, key, sha256, sha512, ripemd, hmac512, hmac256):
    """Hashes and HMAC"""
    import hashlib
    import hmac
    import uhashlib_hw

    data, key, sha256, sha512, ripemd, hmac512, hmac256 = [
        unhexlify(x) for x in (data, key, sha256, sha512, ripemd, hmac512, hmac256)
    ]
    half = len(data) // 2
    for new, want in (
        (hashlib.sha256, sha256),
        (hashlib.sha512, sha512),
        (uhashlib_hw.sha256, sha256),
    ):
        h = new(data[:half])
        h.update(data[half:])
        assert h.digest() == want
    assert hashlib.new("ripemd160", data).digest() == ripemd
    assert hmac.new(key, data, digestmod="sha512").digest() == hmac512
    assert hashlib.hmac_sha512(key, data) == hmac512
    assert hmac.new(key, data, digestmod="sha256").digest() == hmac256


def check_kdf(password, salt, rounds, want512, want256):
    """PBKDF2"""
    import hashlib
    import uhashlib_hw

    password, salt, want512, want256 = [
        unhexlify(x) for x in (password, salt, want512, want256)
    ]
    assert hashlib.pbkdf2_hmac("sha512", password, salt, rounds) == want512
    assert hashlib.pbkdf2_hmac("sha256", password, salt, rounds) == want256
    assert uhashlib_hw.pbkdf2_hmac_sha256(password, salt, rounds) == want256


def check_aes(*args):
    """AES in the modes KEF uses"""
    import ucryptolib
    from ucryptolib import aes

    key, iv, nonce, data, ecb, cbc, ctr, gcm, tag = [unhexlify(x) for x in args]
    padded = data + bytes(-len(data) % 16)
    assert aes(key, ucryptolib.MODE_ECB).encrypt(padded) == ecb
    assert aes(key, ucryptolib.MODE_ECB).decrypt(ecb) == padded
    assert aes(key, ucryptolib.MODE_CBC, iv).encrypt(padded) == cbc
    assert aes(key, ucryptolib.MODE_CBC, iv).decrypt(cbc) == padded
    assert aes(key, ucryptolib.MODE_CTR, nonce=nonce).encrypt(data) == ctr
    assert aes(key, ucryptolib.MODE_CTR, nonce=nonce).decrypt(ctr) == data
    e = aes(key, ucryptolib.MODE_GCM, nonce, mac_len=4)
    assert e.encrypt(data) == gcm
    assert e.digest() == tag
    d = aes(key, ucryptolib.MODE_GCM, nonce, mac_len=4)
    assert d.decrypt(gcm) == data
    d.verify(tag)
    d = aes(key, ucryptolib.MODE_GCM, nonce, mac_len=4)
    d.decrypt(gcm)
    try:
        d.verify(bytes([tag[0] ^ 1]) + tag[1:])
    except ValueError:
        return
    raise AssertionError("accepted a wrong GCM tag")


def check_bip39(entropy, words, seed, xprv):
    """Mnemonics and their seeds"""
    from embit import bip32, bip39

    entropy = unhexlify(entropy)
    assert bip39.mnemonic_from_bytes(entropy) == words
    assert bip39.mnemonic_to_bytes(words) == entropy
    got = bip39.mnemonic_to_seed(words, password="TREZOR")
    assert got == unhexlify(seed)
    assert bip32.HDKey.from_seed(got).to_base58() == xprv


def check_bip32(seed, path, xprv, xpub):
    """Key derivation"""
    from embit import bip32

    key = bip32.HDKey.from_seed(unhexlify(seed)).derive(path)
    assert key.to_base58() == xprv
    assert key.to_public().to_base58() == xpub


def check_psbt(_kind, words, unsigned, want):
    """Signatures, which have to be the same bytes as on the PC"""
    from embit import bip32, bip39
    from embit.psbt import PSBT

    root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(words))
    psbt = PSBT.parse(unhexlify(unsigned))
    assert psbt.sign_with(root) == 2
    assert psbt.serialize() == unhexlify(want)


def check_kef(version):
    """Encryption in each KEF version: opens with its key and with no other"""
    from krux import kef

    # Sixteen blocks which differ, and end in a byte that no version trims
    plain = bytes(i * 7 + 1 & 0xFF for i in range(256))
    iv = bytes(range(kef.MODE_IVS.get(kef.VERSIONS[version]["mode"], 0)))
    sealed = kef.Cipher(b"key", b"salt", 1000).encrypt(plain, version, iv)
    assert sealed.find(plain[:8]) < 0
    assert kef.Cipher(b"key", b"salt", 1000).decrypt(sealed, version) == plain
    try:
        assert kef.Cipher(b"yek", b"salt", 1000).decrypt(sealed, version) is None
    except (ValueError, OSError):
        pass  # what came out does not decompress


def check_krux(name):
    """Tests from Krux's own "Test Suite" page, which has KEF envelopes"""
    from krux.pages.device_tests import DeviceTests

    # These need nothing of the page, which could only be made with the whole UI
    assert getattr(DeviceTests, name)(None)


CHECKS = (
    ("Hashes, HMAC", "hash", check_hash),
    ("PBKDF2", "kdf", check_kdf),
    ("AES", "aes", check_aes),
    ("BIP39", "bip39", check_bip39),
    ("BIP32", "bip32", check_bip32),
    ("PSBT signing", "psbt", check_psbt),
    ("KEF versions", "kef", check_kef),
    ("Krux test suite", "krux", check_krux),
)


def run(display, vectors):
    """Runs every check, listing the results. Returns the number of failures"""
    import sys
    from krux.display import FONT_HEIGHT, FONT_WIDTH
    from krux.themes import theme
    from krux.wdt import wdt

    checks = CHECKS
    try:
        from krux import kef

        vectors = vectors + [["kef", v] for v in kef.VERSIONS if kef.VERSIONS[v]]
    except ImportError:  # a build with no encryption
        checks = [c for c in checks if c[1] != "kef"]
    try:
        # These checks live in the Test Suite page, left out of Krux Lite (its board
        # self test image still has them). kef can be present without it.
        from krux.pages import device_tests  # pylint: disable=unused-import

        for name in (
            "multi_layer_decrypt",
            "hw_acc_hashing",
            "deflate_compression",
            "ecdsa_signatures",
            "schnorr_signatures",
        ):
            vectors.append(["krux", name])
    except ImportError:
        checks = [c for c in checks if c[1] != "krux"]
    display.clear()
    display.draw_hcentered_text("Crypto self test", FONT_HEIGHT)
    y = 3 * FONT_HEIGHT
    start = time.ticks_ms()
    failures = total = 0
    for label, kind, check in checks:
        display.draw_string(10, y, label)
        count = passed = 0
        for vector in vectors:
            if vector[0] != kind:
                continue
            wdt.feed()
            count += 1
            try:
                check(*vector[1:])
                passed += 1
            except Exception as e:
                print("FAILED", vector)
                sys.print_exception(e)
        ok = count > 0 and passed == count
        failures += count - passed if count else 1
        total += count
        result = "%d/%d" % (passed, count)
        color = theme.go_color if ok else theme.no_esc_color
        x = display.width() - 10 - FONT_WIDTH * len(result)
        display.draw_string(x, y, result, color)
        y += FONT_HEIGHT + 10
    seconds = time.ticks_diff(time.ticks_ms(), start) // 1000
    if failures:
        text, color = "%d FAILED" % failures, theme.no_esc_color
    else:
        text, color = "ALL %d PASSED" % total, theme.go_color
    display.draw_hcentered_text(text, y + FONT_HEIGHT, color)
    display.draw_hcentered_text("%d s" % seconds, y + 3 * FONT_HEIGHT)
    print("self test:", text)
    return failures
