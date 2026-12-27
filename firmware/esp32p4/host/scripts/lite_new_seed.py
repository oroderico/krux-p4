# Krux Lite: new seeds from coins and dice, and seeds shown and loaded as word numbers.
# What is expected was made by tools/origo_verify.py of https://github.com/oroderico/origo;
# the runs of 12 words are the ones of its own tests.
RUNS = (
    (
        "Via Coins",
        "12 words",
        "1001111010001000010111011001010100101010110100110110001011001010111010110100111011111110001101001010100011101001000110111",
        "1010010",
        "ozone drill grab fiber curtain grace pudding thank cruise elder eight picnic",
    ),
    (
        "Via D6",
        "12 words",
        "244424443443424442444343442444344433444244434443244424443443424442",
        "1111111",
        "legal winner thank year wave sausage worth useful legal winner thank yellow",
    ),
    (
        "Via D6",
        "24 words",
        "212331111222331241413314342221434121142421223314311413233311223331111323114122334221113211133244433434211341413244124244221212122321443142",
        "100",
        "educate access peace sketch relief unable dance focus lobster head fold act arrange pull animal clarify two drift size bulb extra bind web modify",
    ),
    (
        "Via Coins",
        "24 words",
        "0010011100110101011110010110011001101100010011110111101100100010001101111011010100001001101010100110011000100101111100011001111011110101011110100010100010111010111110100101100000011000010110101010000111101110001100101000110110100000011000000000111110100",
        "110",
        "cheese profit flower sudden waste much tell patrol price couple ladder digital fish begin typical enrich blue steak knee govern sure copy direct session",
    ),
)
FACE = {"1": "Heads", "0": "Tails"}
PLAYED = (0,)  # the others are played by lite_new_seed_d6 and lite_new_seed_24


def expect_pad(title, entered):
    """What there is above the keys: the word, and its entries and the ones missing"""
    lines = user.text().split("\n")
    assert title in lines and entered in lines, (title, entered, lines)


def enter(run, number):
    from embit.wordlists.bip39 import WORDLIST

    menu, length, entries, loose, mnemonic = run
    words = mnemonic.split()
    full = len(words) - 1  # words made only of flips or rolls
    is_d6 = menu == "Via D6"
    per_word = 6 if is_d6 else 11
    ask_at = 66 if is_d6 else 121
    mistakes = number < 2
    keys = list(entries if is_d6 else [FACE[e] for e in entries])
    keys += [FACE[e] for e in loose]
    if not mistakes:
        # The keypad was tried with 12 words: here it only takes too long
        from krux.pages.new_mnemonic.word_by_word import WordByWord

        queue = iter(keys)
        WordByWord._capture = lambda *args: next(queue)
    user.choose("New Mnemonic")
    yield
    if number == 0:
        user.shot("menu")
    user.choose(menu)
    yield
    user.expect("go on to 24")
    if mistakes:
        user.shot("rule")
    user.choose("Yes")
    yield

    declined = undone = asked = reviewed = False
    i = 0
    while i < len(keys) or not asked:
        if i == ask_at and not asked:
            asked = True
            if mistakes:
                user.shot("length")
                yield from change_length(is_d6)
            if len(words) == 12:
                user.choose("Calculate word 12")
            else:
                user.choose("Continue to 24 words")
            yield
            continue
        word_number = min(i // per_word, full)
        if not mistakes:
            # Straight to where something is asked
            i += per_word - i % per_word
            if word_number == full:
                break
        else:
            size = per_word if word_number < full else len(loose)
            title = "Word %d/%d" % (word_number + 1, full)
            shown = (entries + loose)[word_number * per_word : i]
            expect_pad(
                "Last word" if word_number == full else title,
                shown + "_" * (size - len(shown)),
            )
            if i == per_word + 3 and not undone:
                # Undone into the word before, whose last entry is then asked again
                for _ in range(4):
                    user.choose("<")
                    yield
                undone = True
                i -= 4
                continue
            if i == per_word * 3 + 4:
                user.shot("entry")
            if i == len(entries) + 1:
                user.shot("last")
            user.choose(keys[i])
            yield
            i += 1
        if i % per_word == 0 and i // per_word <= full:
            word = words[i // per_word - 1]
            user.expect("%d: %s" % (WORDLIST.index(word) + 1, word))
            if mistakes and i == per_word * 3 and not declined:
                user.shot("word")
                declined = True
                user.choose("No")
                yield
                i -= per_word
                continue
            user.choose("Yes")
            yield
        if i == len(keys) and asked and mistakes and not reviewed:
            # Not the same as on paper: the last flip is asked again
            reviewed = True
            user.choose("No")
            yield
            i -= 1
    for page in range(len(words) // 12):
        user.shot("review")
        for word in words[page * 12 : page * 12 + 12]:
            user.expect(word)
        if page < len(words) // 12 - 1:
            user.tap(120, 160)
            yield
    user.expect("Same as on paper?")
    user.choose("Yes")
    yield
    user.shot("mnemonic")
    for word in words:
        user.expect(word)


def change_length(is_d6):
    """Goes on to 24 words by mistake, and comes back in both ways there are"""
    size = 6 if is_d6 else 11
    two = "44" if is_d6 else "11"
    last = RUNS[1][2][65] if is_d6 else FACE[RUNS[0][2][120]]
    user.expect("7 flips make word 12")
    user.choose("Continue to 24 words")
    yield
    expect_pad("Word 12/23", "_" * size)
    user.choose("<")
    yield
    user.choose("< Back")  # Undoes the last entry
    yield
    before = RUNS[1][2][60:65] if is_d6 else RUNS[0][2][110:120]
    expect_pad("Word 11/11", before + "_")
    user.choose(last)
    yield
    user.choose("Yes")
    yield
    user.choose("Continue to 24 words")
    yield
    for _ in range(2):
        user.choose("4" if is_d6 else "Heads")
        yield
    user.choose("Esc")
    yield
    user.shot("leave")
    user.choose("< Back")
    yield
    expect_pad("Word 12/23", two + "_" * (size - 2))
    user.choose("Esc")
    yield
    user.choose("Discard this seed")
    yield
    user.choose("No")
    yield
    expect_pad("Word 12/23", two + "_" * (size - 2))
    user.choose("Esc")
    yield
    user.choose("Finish with 12 words")
    yield
    expect_pad("Last word", "_" * 7)
    user.choose("<")
    yield
    user.expect("Calculate word 12")


def steps():
    from embit.wordlists.bip39 import WORDLIST

    user.tap(120, 160)
    yield
    user.choose("I understand")
    yield
    for number in PLAYED:
        yield from enter(RUNS[number], number)
        print("SAME AS ORIGO", RUNS[number][:2])
        if number != PLAYED[-1]:
            user.choose("Esc")
            yield
            if "Are you sure?" in user.text():
                user.choose("Yes")
                yield
            while "New Mnemonic" not in user.text():
                user.choose("< Back")
                yield
    # The last one as numbers
    numbers = [WORDLIST.index(word) + 1 for word in RUNS[PLAYED[-1]][4].split()]
    user.choose("Go")
    yield
    user.choose("Continue")
    yield
    user.choose("Backup Mnemonic")
    yield
    user.shot("backup")
    user.choose("Numbers")
    yield
    user.shot("numbers")
    for number in numbers:
        user.expect(str(number))
    assert "Octal" not in user.text()
    print("NUMBERS", numbers)
