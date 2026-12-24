# The MIT License (MIT)

# Copyright (c) 2021-2024 Krux contributors

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
"""AXP2101 power management: battery, power off and the PWR button.

Registers checked against Kern (MIT) and XPowersLib (MIT).
"""

import time

AXP2101_ADDR = 0x34
AXP2101_CHIP_ID = 0x4A

REG_STATUS0 = 0x00
REG_STATUS1 = 0x01
REG_CHIP_ID = 0x03
REG_PMU_CONFIG = 0x10
REG_GAUGE_ENABLE = 0x18
REG_ADC_ENABLE = 0x30
REG_VBAT = 0x34
REG_IRQ_ENABLE_2 = 0x41
REG_IRQ_STATUS_2 = 0x49

# IRQ register 2
PWR_KEY_RELEASED = 0x01
PWR_KEY_PRESSED = 0x02

POWER_OFF_WAIT_MS = 1000


def _read(i2c, reg, size=1):
    return i2c.readfrom_mem(AXP2101_ADDR, reg, size)


def _set_bits(i2c, reg, mask, enable=True):
    value = _read(i2c, reg)[0]
    value = value | mask if enable else value & ~mask
    i2c.writeto_mem(AXP2101_ADDR, reg, value & 0xFF)


class PMUController:
    """Battery and power control"""

    def __init__(self, i2c_device):
        self.i2c = i2c_device
        if _read(self.i2c, REG_CHIP_ID)[0] != AXP2101_CHIP_ID:
            raise ValueError("AXP2101 not found")
        _set_bits(self.i2c, REG_GAUGE_ENABLE, 0x01)

    def enable_adcs(self, enable):
        """Turns the battery voltage measurement on or off"""
        _set_bits(self.i2c, REG_ADC_ENABLE, 0x01, enable)

    def get_battery_voltage(self):
        """Battery voltage in mV, 0 without a battery"""
        if not _read(self.i2c, REG_STATUS0)[0] & 0x08:
            return 0
        high, low = _read(self.i2c, REG_VBAT, 2)
        return (high & 0x1F) << 8 | low

    def usb_connected(self):
        """True when powered from USB"""
        return bool(_read(self.i2c, REG_STATUS0)[0] & 0x20)

    def charging(self):
        """True while the battery is charging"""
        return (_read(self.i2c, REG_STATUS1)[0] >> 5) & 0x03 == 1

    def enter_sleep_mode(self):
        """Powers the board off"""
        _set_bits(self.i2c, REG_PMU_CONFIG, 0x01)
        time.sleep_ms(POWER_OFF_WAIT_MS)


class PMU_Button:  # pylint: disable=C0103
    """The PWR button, which is wired to the AXP2101 and not to a GPIO"""

    PRESSED = 0
    RELEASED = 1

    def __init__(self):
        from krux.i2c import i2c_bus

        self.i2c = i2c_bus
        self.state = PMU_Button.RELEASED
        self.event_flag = False
        _set_bits(self.i2c, REG_IRQ_ENABLE_2, PWR_KEY_PRESSED | PWR_KEY_RELEASED)
        # Forget the press that turned the board on
        self.i2c.writeto_mem(AXP2101_ADDR, REG_IRQ_STATUS_2, 0xFF)

    def _poll(self):
        status = _read(self.i2c, REG_IRQ_STATUS_2)[0]
        status &= PWR_KEY_PRESSED | PWR_KEY_RELEASED
        if not status:
            return
        self.i2c.writeto_mem(AXP2101_ADDR, REG_IRQ_STATUS_2, status)
        if status & PWR_KEY_PRESSED:
            self.event_flag = True
            self.state = PMU_Button.PRESSED
        if status & PWR_KEY_RELEASED:
            self.state = PMU_Button.RELEASED

    def value(self):
        """Returns the button state"""
        self._poll()
        return self.state

    def event(self):
        """Returns True once per press"""
        self._poll()
        flag = self.event_flag
        self.event_flag = False
        return flag
