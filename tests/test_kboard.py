from .shared_mocks import *


def test_ota_slots_only_on_esp32(mocker, multiple_devices):
    """Krux's own updater writes K210 flash addresses, which on the ESP32-P4 hold
    the bootloader and the running firmware"""
    from krux.kboard import kboard

    assert kboard.has_ota_slots is kboard.is_wave_35


def test_wave_35_buttons(mocker, wave_35):
    """The upper button is a GPIO and goes back, the lower one is the PMU's"""
    import sys
    from krux.input import Input
    from krux.buttons import ButtonPagePrev

    pmu_button = sys.modules["pmu"].PMU_Button
    pmu_button.reset_mock()
    controls = Input()

    assert controls.enter is None
    assert controls.page is pmu_button.return_value
    assert isinstance(controls.page_prev, ButtonPagePrev)
    pmu_button.assert_called_once()


def test_wave_35(mocker, wave_35):
    from krux.kboard import kboard

    assert kboard.is_wave_35
    assert not kboard.is_amigo
    assert kboard.has_large_display
    assert kboard.has_touchscreen
    assert kboard.has_backlight
    assert kboard.can_control_brightness
    assert not kboard.can_flip_orientation
    assert not kboard.has_light
