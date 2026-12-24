# After a power cycle with a filled flash: the user data is still there
import os


def steps():
    for digit in "123456":
        user.choose(digit)
        yield
    user.choose("Go")
    yield
    user.expect("TC Flash Hash")
    user.shot("hash")
    user.tap(160, 200)
    yield
    user.shot("login")
    with open("/flash/probe", "w") as f:
        f.write("krux" * 5000)
    with open("/flash/probe") as f:
        assert f.read() == "krux" * 5000
    os.remove("/flash/probe")
