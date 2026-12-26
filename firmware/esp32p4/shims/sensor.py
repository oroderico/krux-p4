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
"""The part of the MaixPy sensor module that Krux uses, for the OmniVision cameras of
the boards. The native _camera module captures the images, this one sets up the
sensor, with what the module of its name knows about it."""

import time
import _camera
from board import config

_chip = __import__(config["krux"].get("camera", "ov5647"))

RGB565 = 2
GRAYSCALE = 4
QVGA = 8
VGA = 16

SKIP_FRAMES_MS = 300

_REG_ID = 0x300A
_REG_VFLIP = 0x3820
_REG_HMIRROR = 0x3821
_REG_METER = 0x5688  # weights of the 4x4 zones the exposure is measured in, two in each

_METER_ALL = b"\x11" * 8
_METER_CENTER = b"\x00\x00\x10\x01\x10\x01\x00\x00"  # the four in the middle

_state = {"running": False, "zoom": False, "gray": False, "framesize": QVGA}


def _read_reg(reg):
    return _chip.bus().readfrom_mem(_chip.ADDRESS, reg, 1, mem_size=16)[0]


def __write_reg(reg, value):
    _chip.bus().writeto_mem(_chip.ADDRESS, reg, value, mem_size=16)


def _set_bits(reg, bits, enable):
    mask, normal = bits
    value = normal ^ mask if enable else normal
    __write_reg(reg, _read_reg(reg) & ~mask | value)


def _stream(enable):
    _chip.stream(__write_reg, enable)


def reset(freq=None, choice=None):
    """Sets up the camera, and leaves it stopped"""
    # pylint: disable=unused-argument
    run(0)
    if get_id() != _chip.ID:
        raise RuntimeError("not an " + _chip.__name__)
    _chip.reset(__write_reg)
    time.sleep_ms(10)
    _chip.after_reset(__write_reg)
    for reg, value in _chip.SETUP:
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
            "no %s, I2C has " % _chip.__name__
            + " ".join(hex(addr) for addr in _chip.bus().scan())
        )


def set_hmirror(enable):
    """Mirrors the image, or not"""
    _set_bits(_REG_HMIRROR, _chip.HMIRROR, enable)


def set_vflip(enable):
    """Turns the image upside down, or not"""
    _set_bits(_REG_VFLIP, _chip.VFLIP, enable)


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
    if enable:
        if not _state["running"]:
            _camera.start()
            _state["running"] = True
            _stream(True)
        return
    was_running = _state["running"]
    _state["running"] = False
    try:
        if was_running:
            _stream(False)
    finally:
        if was_running:
            _camera.stop()
        _chip.power_off()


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
