# Runs in the PC build of Krux Lite, and writes down what check_crypto.py works out again:
# signatures, new seeds, and encrypted QR codes that somebody changed.
import json
import os
import time
from binascii import hexlify


def out(kind, *values):
    print(
        kind,
        json.dumps(
            [hexlify(v).decode() if isinstance(v, bytes) else v for v in values]
        ),
    )


def steps():
    import urandom
    from embit import ec
    from krux import kef
    from krux.context import ctx
    from krux.pages.new_mnemonic import word_by_word
    from embit.bip39 import mnemonic_from_bytes, WORDLIST

    user.tap(120, 160)
    yield
    urandom.seed(int(os.getenv("AUDIT_SEED")))
    share = int(os.getenv("AUDIT_SECONDS")) * 1000 // 2

    def some(count):
        return bytes(urandom.getrandbits(8) for _ in range(count))

    for _ in range(int(os.getenv("AUDIT_SIGNATURES"))):  # they are slow to check
        key, message = ec.PrivateKey(some(32)), some(32)
        out("ECDSA", key.secret, message, key.sign(message).serialize())
        out("SCHNORR", key.secret, message, key.schnorr_sign(message).serialize())

    ctx.input.wait_for_button = lambda *_, **__: 0  # between the pages of 24 words
    end = time.ticks_ms() + share
    while time.ticks_ms() < end:
        is_d6, length = urandom.randrange(2) == 1, 12 if urandom.randrange(2) else 24
        page = word_by_word.WordByWord(ctx, is_d6)
        given = []

        def capture(_title, _entered, _note, coins):
            entry = urandom.choice(
                ["Heads", "Tails"] if coins else ["1", "2", "3", "4"]
            )
            if given and urandom.randrange(50) == 0:
                given.pop()  # takes one back, as a person would
                return word_by_word.UNDO
            given.append(entry)
            return entry

        # The length is asked with 11 words, and taking the last entry back asks again
        page._capture = capture
        page.prompt = lambda *_, **__: True
        word_by_word.choose_length = lambda _page: length
        undo = page._undo

        def careful_undo():
            had = len(page.entries)
            undo()
            if len(page.entries) == had:  # it only forgot the length
                given.append(page.entries[-1])

        page._undo = careful_undo
        out("SEED", is_d6, length, given, mnemonic_from_bytes(page.new_key()))
        words = [urandom.choice(WORDLIST) for _ in range(length - 1)]
        flips = []

        def coin(*_):
            flips.append(urandom.choice(["Heads", "Tails"]))
            return flips[-1]

        page = word_by_word.WordByWord(ctx)
        page._capture = coin
        out("LAST", words, flips, page.last_word(words))

    # Encrypted codes: with another key, or with anything changed, they must not open
    end = time.ticks_ms() + share
    tried = opened = same = right = 0
    modes = {}
    while time.ticks_ms() < end:
        version = urandom.choice([v for v in kef.VERSIONS if kef.VERSIONS[v]["mode"]])
        iv = some(kef.MODE_IVS.get(kef.VERSIONS[version]["mode"], 0))
        plain, label = some(urandom.choice((16, 32))), some(4)
        cipher = kef.Cipher(b"right", label, 10000)
        try:
            sealed = kef.wrap(label, version, 10000, cipher.encrypt(plain, version, iv))
        except ValueError:  # Krux picks another version for these
            continue
        right += cipher.decrypt(kef.unwrap(sealed)[3], version) == plain
        for changed in range(12):
            data, key = bytearray(sealed), b"right"
            if changed == 0:
                key = b"Right"
            else:
                data[urandom.randrange(len(data))] ^= 1 << urandom.randrange(8)
            tried += 1
            try:
                label_, version_, iterations, payload = kef.unwrap(bytes(data))
                if iterations > 20000:
                    continue  # only the time it takes changes
                result = kef.Cipher(key, label_, iterations).decrypt(payload, version_)
            except ValueError:
                continue
            if result is not None:
                opened += 1
                same += result == plain
                name = (
                    kef.VERSIONS[version]["name"]
                    + " -> "
                    + kef.VERSIONS[version_]["name"]
                )
                modes[name] = modes.get(name, 0) + 1
    out("KEF", tried, right, opened, same, modes)
    yield
