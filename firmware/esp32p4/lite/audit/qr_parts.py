# Runs in the PC build of Krux Lite. Strange texts to the code that joins the parts of
# animated QR codes. An error is right, as the page shows it. What is wrong is to take long,
# since the watchdog of the board restarts it after 30 seconds.
import os
import time


def steps():
    import urandom
    from krux.qr import QRPartParser

    user.tap(120, 160)
    yield
    urandom.seed(int(os.getenv("AUDIT_SEED")))
    errors, slowest = {}, (0, "")

    def feed(*texts):
        nonlocal slowest
        start = time.ticks_us()
        error = ""
        try:
            parser = QRPartParser()
            for text in texts:
                parser.parse(text)
                parser.parsed_count()
                parser.total_count()
                if parser.is_complete():
                    parser.result()
                    error = "complete"
                    break
        except Exception as e:
            error = type(e).__name__
        errors[error] = errors.get(error, 0) + 1
        took = time.ticks_us() - start
        if took > slowest[0]:
            slowest = (took, repr(texts)[:120])
        return took, error

    for name, texts in (
        ("a thousand million parts", ["p1of1000000000 x"]),
        ("BBQr, 1295 parts", ["B$2PZZ00AAAA"]),
        ("BBQr, index above the total", ["B$2P0205AAAA"]),
        ("BBQr that is not deflate", ["B$ZP0100AAAAAAAAAAAAAAAA"]),
        (
            "UR, huge sequence",
            ["ur:crypto-psbt/1-4294967295/lpadaxcfaxiacyvwhdfhndhkadclhkaxhnlkktgm"],
        ),
        ("part 0", ["p0of2 x", "p1of2 y"]),
        ("negative", ["p-1of2 x"]),
        ("conflict", ["p1of2 x", "p1of2 y"]),
    ):
        took, error = feed(*texts)
        print("PART %-28s %8d us  %s" % (name, took, error))
    alphabet = "p0123456789of :/$-BZ2HPUTurcrypto-psbtABCDEF" + "\0\xff\u20bf"
    end = time.ticks_ms() + 1000 * int(os.getenv("AUDIT_SECONDS"))
    while time.ticks_ms() < end:
        kind, texts = urandom.randrange(3), []
        total = urandom.randrange(1, 6)
        for _ in range(urandom.randrange(1, 9)):
            index = urandom.randrange(0, total + 1)
            body = "".join(
                urandom.choice(alphabet) for _ in range(urandom.randrange(40))
            )
            if kind == 0:
                text = "p%dof%d %s" % (index, total, body)
            elif kind == 1:
                text = "B$%s%s%02d%02d%s" % (
                    urandom.choice("H2Z"),
                    urandom.choice("PTU"),
                    total,
                    index,
                    "".join(
                        urandom.choice("ABCDEF234567")
                        for _ in range(8 * urandom.randrange(9))
                    ),
                )
            else:
                text = "ur:crypto-psbt/%d-%d/%s" % (index, total, body)
            if urandom.randrange(4) == 0 and text:
                at = urandom.randrange(len(text))
                text = text[:at] + urandom.choice(alphabet) + text[at + 1 :]
            texts.append(text.encode() if urandom.randrange(5) == 0 else text)
        feed(*texts)
    print("PARTS", sum(errors.values()), errors, "slowest", slowest)
    yield
