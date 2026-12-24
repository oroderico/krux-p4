# Loads a test mnemonic by word numbers, shows its keys and signs a PSBT from SD
import os
from binascii import hexlify, unhexlify
from machine import SDCard
from umachine import SDCard as Card

# "abandon" x 11 + "about", a public test vector
NUMBERS = [1] * 11 + [4]


def steps():
    import json
    import vfs

    # A card with the PSBT
    card = Card()
    vfs.VfsFat.mkfs(card)
    card.deinit()
    with open(os.getenv("KRUX_OUT") + "/../expected.json") as f:
        expected = json.load(f)

    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    for label in ("Load Mnemonic", "Other Formats", "Word Numbers", "Decimal", "Yes"):
        user.choose(label)
        yield
    for i, number in enumerate(NUMBERS):
        user.choose(str(number))
        yield
        if i == 0:
            user.shot("keypad")
        user.choose("Go")
        yield
        user.choose("Yes")
        yield
    user.choose("Yes")  # done with 12 words
    yield
    user.shot("numbers")
    user.choose("Yes")
    yield
    user.shot("words")
    user.choose("Go")
    yield
    user.expect("73c5da0a")
    user.shot("wallet")
    user.choose("Load Wallet")
    yield
    user.shot("home")
    user.choose("Extended Public Key")
    yield
    user.shot("xpub-menu")
    user.choose("ZPUB - Text")
    yield
    user.shot("zpub")
    assert expected["zpub"] in user.text().replace("\n", ""), user.text()
    user.tap(160, 440)
    yield
    user.choose("ZPUB - QR Code")
    yield
    user.shot("zpub-qr")
    user.tap(160, 440)
    yield
    user.shot("after-qr")
    user.choose("< Back to Menu")
    yield
    user.choose("< Back")
    yield
    user.choose("Address")
    yield
    user.shot("address-menu")
    user.choose("List Addresses")
    yield
    user.choose("Receive")
    yield
    user.shot("addresses")
    assert expected["address"][:8] in user.text(), user.text()
    for _ in range(3):
        if "Sign" in user.text():
            break
        user.choose("< Back")
        yield

    # The card goes in now: Krux remounts it on each use
    SDCard.remount()
    with open("/sd/tx.psbt", "wb") as f:
        f.write(unhexlify(expected["psbt"]))
    user.choose("Sign")
    yield
    user.shot("sign-menu")
    user.choose("PSBT")
    yield
    user.shot("load-from")
    user.choose("Load from SD card")
    yield
    user.shot("files")
    user.choose("tx.psbt")
    yield
    user.choose("Yes")
    yield
    for i in range(6):
        if "Sign to SD card" in user.text():
            break
        user.shot("review")
        if "Proceed?" in user.text():
            # No previous transactions in this PSBT to check the amounts with
            user.choose("Yes")
        else:
            user.tap(160, 300)
        yield
    user.shot("sign-to")
    user.choose("Sign to SD card")
    yield
    user.shot("file-name")
    user.choose("Go")
    yield
    user.shot("saved")

    from embit.psbt import PSBT

    with open("/sd/tx-signed.psbt", "rb") as f:
        psbt = PSBT.parse(f.read())
    got = [[hexlify(v).decode() for v in i.partial_sigs.values()] for i in psbt.inputs]
    assert got == expected["signatures"], (got, expected["signatures"])
    print("signatures match:", len(got))
    with open("/sd/firmware.bin", "wb") as f:
        f.write(b"\x00" * 5000)  # for reboot.py
