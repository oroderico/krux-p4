# Krux Lite: a new seed from chosen words, with the length asked after the word 11
WORDS = "legal winner thank year wave sausage worth useful legal winner thank".split()


def type_word(word):
    """Types until the word completes itself"""
    for letter in word:
        if "Yes" in user.text():
            break
        user.choose(letter)
        yield
    if "Yes" not in user.text():
        user.choose("Go")
        yield
    user.expect(word)
    user.choose("Yes")
    yield


def steps():
    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield
    user.choose("New Mnemonic")
    yield
    user.choose("Via Words")
    yield
    user.expect("go on to 24")
    user.shot("rule")
    user.choose("Yes")
    yield
    for word in WORDS:
        yield from type_word(word)
    user.shot("length")
    user.choose("< Back")  # The word 11 again
    yield
    user.expect("Word 11")
    yield from type_word(WORDS[-1])
    user.choose("Continue to 24 words")
    yield
    user.expect("Word 12")
    for word in ("abandon", "zoo"):
        yield from type_word(word)
    user.expect("Word 14")
    user.choose("Esc")
    yield
    user.shot("leave")
    user.choose("< Back")
    yield
    user.expect("Word 14")
    user.choose("Esc")
    yield
    user.choose("Finish with 12 words")
    yield
    user.expect("Leave blank")
    user.tap(120, 160)
    yield
    user.expect("Word 12")
    yield from type_word("yellow")
    user.shot("mnemonic")
    for word in WORDS + ["yellow"]:
        user.expect(word)
    user.expect("b8688df1")
    print("NEW FROM WORDS")
