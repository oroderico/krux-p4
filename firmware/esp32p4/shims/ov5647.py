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
"""What sensor.py has to know about the OV5647, on a MIPI CSI port"""

from krux.i2c import i2c_bus

ID = 0x5647
ADDRESS = 0x36

_REG_STREAM = 0x0100
_REG_MIPI_CTRL = 0x4800

# 800x800, RAW8, 50 fps, two lanes at 400 Mbps, 24 MHz input clock.
# From Espressif's esp_cam_sensor component, ov5647 (Apache-2.0), with the
# highest gain (0x3A18, 0x3A19) changed to the end of the analog range.
# pylint: disable=line-too-long
SETUP = (
    (0x3034, 0x18),
    (0x3035, 0x41),
    (0x3036, 0x80),
    (0x303C, 0x11),
    (0x3106, 0xF5),
    (0x3821, 0x03),
    (0x3820, 0x41),
    (0x3827, 0xEC),
    (0x370C, 0x0F),
    (0x3612, 0x59),
    (0x3618, 0x00),
    (0x5000, 0xFF),
    (0x583E, 0xF0),
    (0x583F, 0x20),
    (0x5002, 0x41),
    (0x5003, 0x08),
    (0x5A00, 0x08),
    (0x3000, 0x00),
    (0x3001, 0x00),
    (0x3002, 0x00),
    (0x3016, 0x08),
    (0x3017, 0xE0),
    (0x3018, 0x44),
    (0x301C, 0xF8),
    (0x301D, 0xF0),
    (0x3A18, 0x01),
    (0x3A19, 0xFF),
    (0x3C01, 0x80),
    (0x3C00, 0x40),
    (0x3B07, 0x0C),
    (0x380C, 0x07),
    (0x380D, 0x68),
    (0x380E, 0x03),
    (0x380F, 0xD8),
    (0x3814, 0x31),
    (0x3815, 0x31),
    (0x3708, 0x64),
    (0x3709, 0x52),
    (0x3800, 0x01),
    (0x3801, 0xF4),
    (0x3802, 0x00),
    (0x3803, 0x00),
    (0x3804, 0x0A),
    (0x3805, 0x3F),
    (0x3806, 0x07),
    (0x3807, 0xA1),
    (0x3808, 0x03),
    (0x3809, 0x20),
    (0x380A, 0x03),
    (0x380B, 0x20),
    (0x3810, 0x00),
    (0x3811, 0x08),
    (0x3812, 0x00),
    (0x3813, 0x00),
    (0x3630, 0x2E),
    (0x3632, 0xE2),
    (0x3633, 0x23),
    (0x3634, 0x44),
    (0x3636, 0x06),
    (0x3620, 0x64),
    (0x3621, 0xE0),
    (0x3600, 0x37),
    (0x3704, 0xA0),
    (0x3703, 0x5A),
    (0x3715, 0x78),
    (0x3717, 0x01),
    (0x3731, 0x02),
    (0x370B, 0x60),
    (0x3705, 0x1A),
    (0x3F05, 0x02),
    (0x3F06, 0x10),
    (0x3F01, 0x0A),
    (0x3A08, 0x01),
    (0x3A09, 0x27),
    (0x3A0A, 0x00),
    (0x3A0B, 0xF6),
    (0x3A0D, 0x04),
    (0x3A0E, 0x03),
    (0x3A0F, 0x58),
    (0x3A10, 0x50),
    (0x3A1B, 0x58),
    (0x3A1E, 0x50),
    (0x3A11, 0x60),
    (0x3A1F, 0x28),
    (0x4001, 0x02),
    (0x4004, 0x02),
    (0x4000, 0x09),
    (0x4837, 0x14),
    (0x4050, 0x6E),
    (0x4051, 0x8F),
)
# pylint: enable=line-too-long


def bus():
    """The I2C bus of the sensor"""
    return i2c_bus


def power_off():
    """It is always on"""


def reset(write_reg):
    """Starts the reset of the registers"""
    write_reg(_REG_STREAM, 0)
    write_reg(0x0103, 1)


def after_reset(write_reg):
    """Before the setup"""
    write_reg(_REG_MIPI_CTRL, 0x01)


def stream(write_reg, enable):
    """Starts or stops the images"""
    # The clock lane idles between frames, and is off when not streaming
    write_reg(_REG_MIPI_CTRL, 0x24 if enable else 0x25)
    write_reg(_REG_STREAM, 1 if enable else 0)


# Bits that mirror the image, or turn it upside down, and their value when it is not
HMIRROR = (0x02, 0x02)
VFLIP = (0x02, 0)
