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
"""Waveshare ESP32-P4-WIFI6-Touch-LCD-3.5"""

# Same layout as the board.py files of the K210 devices. The panel and SD wiring
# is in mpconfigboard.h, because native code drives them.
config = {
    "type": "wave_35",
    "lcd": {"height": 320, "width": 480, "invert": 0, "lcd_type": 0},
    "sdcard": {},
    "board_info": {
        "BOOT_KEY": 35,
        "I2C_SDA": 7,
        "I2C_SCL": 8,
        # Printer TX and RX, side by side on the rear header
        "CONNEXT_A": 32,
        "CONNEXT_B": 33,
        # Pins of the rear header that nothing on the board uses. 34 to 36, also
        # there, choose how the chip boots
        "FREE_PINS": (2, 3, 4, 5, 30, 31, 32, 33, 46, 47, 48, 51, 52),
    },
    "krux": {
        "pins": {
            # BOOT, the upper button. The middle one is a hardware reset, and the
            # lower one (PWR) acts as PAGE through pmu.PMU_Button
            "BUTTON_C": 35,
            "TOUCH_IRQ": 50,
            "I2C_SDA": 7,
            "I2C_SCL": 8,
            "BACKLIGHT": 28,
        },
        "display": {"touch": True, "font": [12, 24], "font_wide": [24, 24]},
    },
}
