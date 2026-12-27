# Krux Lite: a new seed from chosen words. After the word 11 it asks for the length, and the
# last word comes from coin flips, with nothing picked by the device. The last words are
# the ones tools/origo_verify.py gives for the same bits.
WORDS = "legal winner thank year wave sausage worth useful legal winner thank".split()
MORE = (
    "year wave sausage worth useful legal winner thank year wave sausage worth".split()
)
LAST_OTHER = "science"  # of the flips 1100000
LAST_24 = "pig"  # of the flips 101
PLAYED = 12  # lite_new_words_24 plays the other one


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


def flip(bits):
    for bit in bits:
        user.choose("Heads" if bit == "1" else "Tails")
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
    user.choose("Go")  # with nothing typed: asks for the same word again
    yield
    user.expect("Word 1")
    for word in WORDS:
        yield from type_word(word)
    user.shot("length")
    yield from (make_12 if PLAYED == 12 else make_24)()


def make_12():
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
    user.choose("< Back")
    yield
    user.expect("Word 14")
    user.choose("Esc")
    yield
    user.choose("Finish with 12 words")
    yield
    user.expect("Last word, flip 1/7")
    user.choose("<")
    yield
    user.choose("Calculate word 12")
    yield
    yield from flip("110")
    user.choose("<")
    yield
    user.expect("Last word, flip 3/7")
    user.choose("Esc")
    yield
    user.choose("No")
    yield
    user.expect("Last word, flip 3/7")
    user.shot("flips")
    yield from flip("00000")
    user.expect(LAST_OTHER)
    user.choose("No")
    yield
    yield from flip("1111111")
    user.shot("last")
    user.expect("yellow")
    user.choose("Yes")
    yield
    user.shot("mnemonic")
    for word in WORDS + ["yellow"]:
        user.expect(word)
    user.expect("b8688df1")
    print("NEW FROM WORDS")


def make_24():
    user.choose("Continue to 24 words")
    yield
    for word in MORE:
        yield from type_word(word)
    user.expect("Last word, flip 1/3")
    user.choose("<")  # The word 23 again
    yield
    user.expect("Word 23")
    yield from type_word(MORE[-1])
    yield from flip("10")
    user.choose("Esc")
    yield
    user.choose("< Back")
    yield
    user.expect("Last word, flip 3/3")
    yield from flip("1")
    user.expect(LAST_24)
    user.choose("Yes")
    yield
    user.shot("mnemonic")
    for word in WORDS + MORE + [LAST_24]:
        user.expect(word)
    print("NEW FROM WORDS")
