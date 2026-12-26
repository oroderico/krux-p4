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
"""The part of the MaixPy sensor module that Krux uses, for an OV5647 camera.
The native _camera module captures the images, this one sets up the sensor."""

import time
import _camera
from krux.i2c import i2c_bus

RGB565 = 2
GRAYSCALE = 4
QVGA = 8
VGA = 16

OV5647_ADDRESS = 0x36
OV5647_ID = 0x5647

SKIP_FRAMES_MS = 300

_REG_STREAM = 0x0100
_REG_RESET = 0x0103
_REG_ID = 0x300A
_REG_VFLIP = 0x3820
_REG_HMIRROR = 0x3821
_REG_MIPI_CTRL = 0x4800
_REG_METER = 0x5688  # weights of the 4x4 zones the exposure is measured in, two in each

_METER_ALL = b"\x11" * 8
_METER_CENTER = b"\x00\x00\x10\x01\x10\x01\x00\x00"  # the four in the middle

# 800x800, RAW8, 50 fps, two lanes at 400 Mbps, 24 MHz input clock.
# From Espressif's esp_cam_sensor component, ov5647 (Apache-2.0), with the
# highest gain (0x3A18, 0x3A19) changed to the end of the analog range.
# pylint: disable=line-too-long
_SETUP = (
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

_state = {"running": False, "zoom": False, "gray": False, "framesize": QVGA}


def _read_reg(reg):
    return i2c_bus.readfrom_mem(OV5647_ADDRESS, reg, 1, mem_size=16)[0]


def __write_reg(reg, value):
    i2c_bus.writeto_mem(OV5647_ADDRESS, reg, value, mem_size=16)


def _set_bit(reg, bit, enable):
    value = _read_reg(reg) & ~(1 << bit)
    __write_reg(reg, value | (1 << bit if enable else 0))


def _stream(enable):
    # The clock lane idles between frames, and is off when not streaming
    __write_reg(_REG_MIPI_CTRL, 0x24 if enable else 0x25)
    __write_reg(_REG_STREAM, 1 if enable else 0)


def reset(freq=None, choice=None):
    """Sets up the camera, and leaves it stopped"""
    # pylint: disable=unused-argument
    run(0)
    if get_id() != OV5647_ID:
        raise RuntimeError("not an OV5647")
    __write_reg(_REG_STREAM, 0)
    __write_reg(_REG_RESET, 1)
    time.sleep_ms(10)
    __write_reg(_REG_MIPI_CTRL, 0x01)
    for reg, value in _SETUP:
        __write_reg(reg, value)
    _stream(False)
    set_framesize(QVGA)
    set_pixformat(RGB565)


def get_id():
    """Returns the model of the sensor"""
    try:
        return _read_reg(_REG_ID) << 8 | _read_reg(_REG_ID + 1)
    except OSError:
        # Tells apart a loose cable from another model of camera
        raise OSError(
            "no OV5647, I2C has " + " ".join(hex(addr) for addr in i2c_bus.scan())
        )


def set_hmirror(enable):
    """Mirrors the image, or not"""
    # Mirrored is how the setup above leaves it
    _set_bit(_REG_HMIRROR, 1, not enable)


def set_vflip(enable):
    """Turns the image upside down, or not"""
    _set_bit(_REG_VFLIP, 1, enable)


def set_pixformat(pixformat):
    """Colour or grayscale images"""
    _state["gray"] = pixformat == GRAYSCALE


def _set_zoom(enable):
    """Zooms in or out, and leaves what is out of view out of the exposure"""
    _state["zoom"] = enable
    for i, weights in enumerate(_METER_CENTER if enable else _METER_ALL):
        __write_reg(_REG_METER + i, weights)


def set_framesize(framesize):
    """QVGA is the center of the picture at half size. VGA only takes effect
    along with set_windowing."""
    _state["framesize"] = framesize
    _set_zoom(False)


def set_windowing(roi):
    """A QVGA window in the center of VGA zooms in twice"""
    _set_zoom(_state["framesize"] == VGA and tuple(roi[-2:]) == (320, 240))


def run(enable):
    """Starts or stops capturing"""
    if bool(enable) == _state["running"]:
        return
    if enable:
        _camera.start()
        _state["running"] = True
        _stream(True)
    else:
        _state["running"] = False
        try:
            _stream(False)
        finally:
            _camera.stop()


def skip_frames():
    """Lets the exposure settle"""
    if _state["running"]:
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < SKIP_FRAMES_MS:
            _camera.skip()


def snapshot():
    """Returns the next image, which overwrites the one before"""
    if not _state["running"]:
        raise RuntimeError("camera is stopped")
    return _camera.snapshot(_state["zoom"], _state["gray"])
