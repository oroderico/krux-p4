# Runs in the PC build of Krux Lite. Plays the transactions of cases.json through the
# signing page, answering Yes to every question, and writes down what the page said and what
# it signed. With AUDIT_SEED it also plays damaged copies of them, for AUDIT_SECONDS.
import json
import os
import time
from binascii import hexlify, unhexlify


def steps():
    import urandom
    from embit.networks import NETWORKS
    from krux.context import ctx
    from krux.key import P2TR, P2WPKH, TYPE_SINGLESIG, Key
    from krux.pages.home_pages.home import Home
    from krux.qr import FORMAT_NONE
    from krux.wallet import Wallet

    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield

    words = "abandon " * 11 + "about"
    wallets = {
        kind: Wallet(Key(words, TYPE_SINGLESIG, NETWORKS["test"], script_type=kind))
        for kind in (P2WPKH, P2TR)
    }
    page = Home(ctx)
    said, signed, data = [], [], [None]

    def prompt(text, *_, **__):
        said.append(user.text())
        return True

    def sign_menu(signer, _filename, _outputs):
        signer.sign()
        signed.append(signer.psbt.serialize())

    screens = []
    page.prompt = prompt
    page.load_psbt = lambda: (data[0], FORMAT_NONE, "")
    page._display_transaction_for_review = screens.extend
    page._sign_menu = sign_menu

    def play(name, psbt, kind, always):
        said.clear()
        signed.clear()
        screens.clear()
        data[0] = psbt
        ctx.wallet = wallets[kind]
        start = time.ticks_ms()
        error = ""
        try:
            page.sign_psbt()
        except Exception as e:  # Krux shows it and goes back to the menu
            error = repr(e)
        if signed or always:
            print(
                "CASE",
                json.dumps(
                    {
                        "name": name,
                        "error": error,
                        "said": said,
                        "screens": screens,
                        "ms": time.ticks_ms() - start,
                        "given": hexlify(psbt).decode(),
                        "signed": hexlify(signed[0]).decode() if signed else "",
                    }
                ),
            )
        return error

    with open(os.getenv("KRUX_OUT") + "/../cases.json") as f:
        cases = json.load(f)
    cases = [
        (c["name"], unhexlify(c["psbt"]), P2TR if "taproot" in c["name"] else P2WPKH)
        for c in cases
    ]
    seed = os.getenv("AUDIT_SEED")
    if not seed:
        for case in cases:
            play(*case, True)
        return
    urandom.seed(int(seed))
    end = time.ticks_ms() + 1000 * int(os.getenv("AUDIT_SECONDS"))
    count, errors = 0, {}
    while time.ticks_ms() < end:
        name, psbt, kind = cases[urandom.randrange(len(cases))]
        psbt = bytearray(psbt)
        for _ in range(urandom.randrange(1, 4)):
            at = urandom.randrange(len(psbt))
            what = urandom.randrange(5)
            if what == 0:
                psbt[at] = urandom.getrandbits(8)
            elif what == 1:
                psbt[at] ^= 1 << urandom.randrange(8)
            elif what == 2:
                psbt = psbt[:at] + psbt[at + urandom.randrange(1, 40) :]
            elif what == 3:
                psbt = psbt[: at + urandom.randrange(1, 40)] + psbt[at:]
            else:
                psbt[at] = (0, 1, 0x7F, 0x80, 0xFC, 0xFD, 0xFE, 0xFF)[
                    urandom.randrange(8)
                ]
            if not psbt:
                break
        error = play(name, bytes(psbt), kind, False).split("(")[0]
        errors[error] = errors.get(error, 0) + 1
        count += 1
    print("PLAYED", count, errors)
    yield
