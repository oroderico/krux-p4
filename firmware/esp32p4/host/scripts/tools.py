# Flash map, tamper check flash hash, QR code saved as an image, and Krux's own
# test suite
import os


def steps():
    import flash
    import hostsim
    import image
    import lcd

    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield

    # Images of any size, on their own
    img = image.Image(size=(40, 30))
    img.draw_rectangle(10, 5, 20, 10, lcd.WHITE, fill=True)
    img.draw_rectangle((0, 0, 40, 30), color=lcd.WHITE)
    img.draw_line(12, 20, 27, 20, lcd.WHITE)
    img.to_grayscale().binary([(125, 255)])
    count = sum(img.to_bytes()) // 255
    assert count == 200 + 2 * 40 + 2 * 28 + 16, count
    assert (img.get_pixel(12, 20), img.get_pixel(12, 21)) == (255, 0)
    assert img.get_pixel(40, 0) is None
    stats = img.get_statistics(roi=(10, 5, 20, 10))
    assert stats.median() == 255 and img.get_statistics().median() == 0
    assert 0 <= img.get_histogram().get_threshold().value() < 255
    # The outline and the inner shapes do not touch
    found = [b.rect() for b in img.find_blobs([(125, 255)], x_stride=1)]
    assert sorted(found) == [(0, 0, 39, 29), (10, 5, 19, 9)], found
    for bad in ((50, 50, 5, 5), (0, 0, 0, 0)):
        try:
            img.get_statistics(roi=bad)
            raise AssertionError("took a bad roi")
        except ValueError:
            pass

    user.choose("Tools")
    yield
    # Something that looks like firmware
    for addr in range(0x20000, 0x420000, 4096):
        hostsim.flash_write(addr, b"firmware" * 512)
    user.choose("Flash Tools")
    yield
    user.choose("Flash Map")
    yield 4200  # one turn per block
    user.shot("flash-map")
    user.tap(160, 200)
    yield

    # The hash needs a tamper check code, set here without going through the UI
    from krux.hashes import sha256_hw, pbkdf2_hmac_sha256_hw
    from krux.krux_settings import TC_CODE_PATH, TC_CODE_PBKDF2_ITERATIONS
    from machine import unique_id

    code = b"123456"
    with open(TC_CODE_PATH, "wb") as f:
        secret = sha256_hw(code).digest()
        f.write(pbkdf2_hmac_sha256_hw(secret, unique_id(), TC_CODE_PBKDF2_ITERATIONS))
    user.ctx.tc_code_enabled = True
    hashes = []
    for i in range(3):
        if i == 2:  # a change in the data shows
            flash.write(0xF00000, b"changed")
        user.choose("TC Flash Hash")
        yield
        for digit in code.decode():
            user.choose(digit)
            yield
        user.choose("Go")
        yield
        user.expect("TC Flash Hash")
        user.shot("flash-hash")
        hashes.append(user.text())
        user.tap(160, 200)
        yield
    assert hashes[0] == hashes[1] != hashes[2], hashes
    user.choose("< Back")
    yield

    for label in ("Device Tests", "Test Suite"):
        user.choose(label)
        yield
    user.shot("test-suite")
    user.expect("success rate: 100%")
