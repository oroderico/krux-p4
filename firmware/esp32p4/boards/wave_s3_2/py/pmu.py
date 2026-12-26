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
"""Battery voltage and power off of a board without a power management chip.

A third of the voltage of the battery goes to a pin. Nothing tells if the USB cable is
connected or the battery charges. Off is deep sleep, from which the BOOT button wakes
the board up as Blockstream Jade does on it.
"""

import _system
from umachine import ADC, Pin

BATTERY_PIN = 5
DIVIDER = 3
SAMPLES = 16  # the reading is noisy
# The protection of a lithium battery cuts it off before this
MIN_BATTERY_MV = 2500


class PMUController:
    """Tells the battery voltage. The rest is what Krux expects from a power chip."""

    def __init__(self, _i2c_device):
        self.adc = ADC(Pin(BATTERY_PIN))
        # Raises an error if the chip has no calibration. Krux then shows no battery.
        self.adc.read_uv()

    def enable_adcs(self, _enable):
        """The measurement takes no turning on"""

    def get_battery_voltage(self):
        """Battery voltage in mV, 0 without a battery"""
        try:
            total = sum(self.adc.read_uv() for _ in range(SAMPLES))
        except OSError:
            return 0
        voltage = total * DIVIDER // SAMPLES // 1000
        return voltage if voltage >= MIN_BATTERY_MV else 0

    def usb_connected(self):
        """Unknown on this board"""
        return False

    def charging(self):
        """Unknown on this board"""
        return False

    def enter_sleep_mode(self):
        """Wipes the memory and turns off, until BOOT is pressed"""
        _system.power_off()
