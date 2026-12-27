# Krux Lite: every menu shows only what it should, and settings are the only thing kept
import sys

GONE = (
    "Tools",
    "From Storage",
    "Other Formats",
    "Via Camera",
    "Via D20",
    "Word Numbers",
    "Hexadecimal",
    "Encrypt",
    "Descriptor",
    "BIP85",
    "XOR",
    "Message",
    "SD card",
    "SD Card",
    "Print",
    "Policy Type",
    "Locale",
    "Persist",
    "Encryption",
    "Tamper",
    "TC Flash",
    "Legacy",
    "Nested",
    "Touchscreen",
)


def check(name, *present):
    user.shot(name)
    for text in present:
        user.expect(text)
    for text in GONE:
        assert text not in user.text(), "%s shows %r: %r" % (name, text, user.text())


def steps():
    from krux.kboard import kboard

    assert kboard.is_lite
    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield
    check("login", "Load Mnemonic", "New Mnemonic", "Settings", "About", "Shutdown")
    user.choose("New Mnemonic")
    yield
    check("new", "Via Words", "Via Coins", "Via D6")
    user.choose("< Back")
    yield
    user.choose("Settings")
    yield
    check("settings", "Default Wallet", "Hardware", "Appearance", "Security")
    user.choose("Default Wallet")
    yield
    check("wallet", "Network", "Script Type")
    user.choose("Script Type")
    yield
    for _ in range(3):
        check("script")
        user.choose(">")
        yield
    user.choose("Esc") if "Esc" in user.text() else user.choose("Go")
    yield
    user.choose("< Back")
    yield
    for label in ("Hardware", "Security", "Appearance"):
        user.choose(label)
        yield
        check(label)
        user.choose("< Back")
        yield
    user.choose("Appearance")
    yield
    if "Theme" in user.text():
        user.choose("Theme")
        yield
    names = []
    for _ in range(5):
        names.append(user.strings[1][2])
        user.shot("theme")
        user.choose(">")
        yield
    print("themes", names)
    print("modules", sorted(m for m in sys.modules if "encrypt" in m or "kef" in m))
