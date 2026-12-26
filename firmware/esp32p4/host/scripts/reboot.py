# After first_boot.py, with the same flash
import os


def steps():
    from board import config
    from krux.krux_settings import Settings
    from krux.power import power_manager
    from umachine import ADC

    user.shot("login")
    user.expect("Load Mnemonic")  # no disclaimer this time
    # A firmware.bin on the card is ignored: Krux's updater is for the K210
    if "firmware.bin" in os.listdir("/sd"):
        print("firmware.bin ignored")
    assert Settings().hardware.display.brightness == "4"
    if config["type"] == "wave_43":
        for microvolts, charge in ((1400000, 1), (1200000, 0.5), (1000000, 0)):
            ADC.uv = microvolts
            assert power_manager.has_battery()
            assert power_manager.battery_charge_remaining() == charge
        ADC.uv = 100000
        assert not power_manager.has_battery()
    user.choose("Tools")
    yield
    user.shot("tools")
    user.choose("< Back")
    yield
    user.choose("About")
    yield
    user.shot("about")
    user.tap(160, 200)
    yield
    user.shot("about-qr")
    user.tap(160, 200)
    yield
    user.choose("Shutdown")
    yield
    user.shot("shutdown")
    user.choose("Yes")
    yield
    raise AssertionError("still on")
