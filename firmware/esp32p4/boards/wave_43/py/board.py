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
"""Waveshare ESP32-P4-WIFI6-Touch-LCD-4.3"""

config = {
    "type": "wave_43",
    # What Krux draws on. The panel has 480x800 pixels: it shows 1.5 times larger
    "lcd": {"height": 320, "width": 533, "invert": 0, "lcd_type": 0},
    "sdcard": {},
    "board_info": {
        "BOOT_KEY": 35,
        "I2C_SDA": 7,
        "I2C_SCL": 8,
        # The backlight is brighter the longer its pin is low
        "BACKLIGHT_INVERTED": True,
        # Pins that a printer may use: none until the header of this board is checked
        "FREE_PINS": (),
    },
    "krux": {
        "pins": {
            # BOOT, the only button that the firmware can read
            "BUTTON_B": 35,
            "I2C_SDA": 7,
            "I2C_SCL": 8,
            "BACKLIGHT": 26,
        },
        "display": {
            "touch": True,
            # The touch controller gives positions on the panel
            "panel_width": 480,
            "font": [12, 24],
            "font_wide": [24, 24],
        },
    },
}
