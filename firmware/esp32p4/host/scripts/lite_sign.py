# Krux Lite: words typed, backup, passphrase, address, xpub, PSBT signed over QR codes,
# then off
import os

FRAMES = os.getenv("KRUX_OUT") + "/../"


def steps():
    import hostsim

    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield
    hostsim.camera_load(FRAMES + "seed.rgb565")
    for label in ("Load Mnemonic", "QR Code"):
        user.choose(label)
        yield
    user.shot("words")
    user.expect("abandon")
    user.choose("Go")
    yield
    user.shot("info")
    user.expect("73c5da0a")
    user.expect("Testnet")  # by default. The transaction is of the other one
    for label in ("Customize", "Network", "Mainnet"):
        user.choose(label)
        yield
    user.expect("Mainnet")
    user.choose("< Back")
    yield
    user.expect("m/84h/0h/0h")
    user.choose("Passphrase")
    yield
    user.shot("passphrase")
    user.choose("Type BIP39 Passphrase")
    yield
    for key in "krux":
        user.choose(key)
        yield
    user.shot("typed")
    user.choose("Esc")
    yield
    if "Are you sure?" in user.text():
        user.choose("Yes")
        yield
    if "Type BIP39 Passphrase" in user.text():
        user.choose("< Back")
        yield
    user.expect("73c5da0a")
    user.choose("Load Wallet")
    yield
    user.shot("home")
    for label in ("Backup", "Words"):
        user.choose(label)
        yield
        user.shot(label)
        assert "Encrypt" not in user.text() and "Other" not in user.text()
    user.expect("about")
    user.tap(120, 160)
    yield
    user.choose("QR Code")
    yield
    user.shot("backup-qr")
    user.choose("< Back")
    yield
    user.choose("< Back")
    yield
    user.choose("Extended Public Key")
    yield
    user.shot("xpub")
    user.choose("< Back")
    yield
    user.choose("Wallet")
    yield
    user.shot("wallet")
    user.choose("Customize")
    yield
    user.shot("customize-asks")
    assert "Descriptor" not in user.text()
    user.choose("Yes")
    yield
    user.shot("customize")
    assert "Policy" not in user.text()
    user.choose("Script Type")
    yield
    user.shot("script")
    assert "Legacy" not in user.text() and "Nested" not in user.text()
    user.choose("Taproot")
    yield
    user.shot("taproot")
    user.expect("86h")
    user.choose("Script Type")
    yield
    user.choose("Native")
    yield
    user.expect("84h")
    user.choose("< Back")
    yield
    if "Wallet" not in user.text() or "Customize" in user.text():
        user.choose("< Back")
        yield
    user.choose("Address")
    yield
    user.shot("address")
    assert "Export" not in user.text()
    for label in ("List Addresses", "Receive"):
        user.choose(label)
        yield
        user.shot(label)
    user.expect("bc1q")
    for _ in range(3):
        user.choose("< Back")
        yield
    hostsim.camera_load(FRAMES + "psbt_ur.rgb565")
    user.choose("Sign")
    yield
    for _ in range(10):
        user.shot("review")
        if "Sign to QR code" in user.text():
            break
        if "Proceed?" in user.text():
            user.choose("Yes")
        else:
            user.tap(120, 160)
        yield
    assert "SD" not in user.text()
    user.choose("Sign to QR code")
    yield
    user.shot("signed")
    user.tap(120, 160)
    yield
    user.expect("Done?")
    user.choose("Yes")
    yield
    user.choose("Shutdown")
    yield
    user.choose("Yes")
    yield
    raise AssertionError("still on")
