# Krux Lite: a seed loaded from its word numbers, which count from 1
WORDS = "legal winner thank year wave sausage worth useful legal winner thank yellow".split()


def steps():
    from embit.wordlists.bip39 import WORDLIST

    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield
    user.choose("Load Mnemonic")
    yield
    user.shot("load")
    user.choose("Numbers")
    yield
    user.choose("Yes")
    yield
    for i, word in enumerate(WORDS):
        number = str(WORDLIST.index(word) + 1)
        for digit in number:
            user.choose(digit)
            yield
        if "%s: %s" % (number, word) not in user.text():
            user.choose("Go")  # short numbers do not go on by themselves
            yield
        user.expect("%s: %s" % (number, word))
        if i == 0:
            user.shot("word")
        user.choose("Yes")
        yield
    user.expect("Done?")
    user.choose("Yes")
    yield
    for _ in range(3):
        user.shot("mnemonic")
        if "Load Wallet" in user.text():
            break
        # First the numbers, and then the words
        for word in WORDS:
            number = str(WORDLIST.index(word) + 1)
            user.expect(number if "Numbers:" in user.text() else word)
        (
            user.choose("Go")
            if "Go" in user.text()
            else user.choose("Yes") if "Yes" in user.text() else user.tap(120, 160)
        )
        yield
    user.expect("b8688df1")  # as Origo shows it
    print("LOADED FROM NUMBERS")
