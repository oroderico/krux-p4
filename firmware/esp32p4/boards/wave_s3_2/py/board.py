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
"""Waveshare ESP32-S3-Touch-LCD-2, which runs Krux Lite"""

# There is no "sdcard": the slot shares its wires with the display, and is not used
config = {
    "type": "wave_s3_2",
    "lcd": {"height": 240, "width": 320, "invert": 0, "lcd_type": 0},
    "board_info": {
        "BOOT_KEY": 0,
        "I2C_SDA": 48,
        "I2C_SCL": 47,
        # Krux Lite has no printers
        "FREE_PINS": (),
    },
    "krux": {
        # Only the essential features, see lite/README.md
        "lite": True,
        "camera": "ov5640",
        "pins": {
            # BOOT, the only button that the firmware can read
            "BUTTON_B": 0,
            "TOUCH_IRQ": 46,
            "I2C_SDA": 48,
            "I2C_SCL": 47,
            "BACKLIGHT": 1,
            "CAMERA_SDA": 21,
            "CAMERA_SCL": 16,
        },
        "display": {"touch": True, "font": [10, 20], "font_wide": [20, 20]},
    },
}
