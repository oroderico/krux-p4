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
# pylint: disable=W0231

# A GT911 with neither its reset nor its interrupt pin connected: it is asked for news
# every time Krux looks. The pins also choose its address, so it can have any of two.
# Discarding at start the touch that caused a restart is from kkdao's ESP32-P4 port.

import time
import board
from krux.touchscreens import Touchscreen
from krux.i2c import i2c_bus

GT911_ADDRESSES = (0x5D, 0x14)

# Bit 7: there is a report to read, bits 0 to 3: number of fingers in it
GT911_STATUS = 0x814E
# Low and high bytes of x, then of y
GT911_POINT_1 = 0x8150
NEW_REPORT = 0x80
FINGERS = 0x0F

# It reports every few ms while there is a finger. The report of a finger that left
# while nobody was looking may be lost.
RELEASE_MS = 100


class GT911Polled(Touchscreen):
    """GT911 capacitive touchscreen controller without interrupts"""

    def __init__(self):
        self.addr = None
        self.event_flag = False
        self.irq_point = None
        self.point = None
        self.last_report = 0
        # Krux may draw on a screen smaller than the panel
        self.width = board.config["lcd"]["height"]
        self.panel_width = board.config["krux"]["display"]["panel_width"]

    def activate(self):
        """Finds the controller, and drops what it had to tell"""
        for addr in GT911_ADDRESSES:
            try:
                self._clear_status(addr)
                self.addr = addr
                return
            except OSError:
                pass
        print("GT911 not found")

    @staticmethod
    def _clear_status(addr):
        i2c_bus.writeto_mem(addr, GT911_STATUS, 0, mem_size=16)

    def _poll(self):
        """Updates the point that is being touched"""
        if self.addr is None:
            return
        point = None
        try:
            status = i2c_bus.readfrom_mem(self.addr, GT911_STATUS, 1, mem_size=16)[0]
            if status & NEW_REPORT:
                if status & FINGERS:
                    data = i2c_bus.readfrom_mem(
                        self.addr, GT911_POINT_1, 4, mem_size=16
                    )
                    point = (
                        (data[0] | data[1] << 8) * self.width // self.panel_width,
                        (data[2] | data[3] << 8) * self.width // self.panel_width,
                    )
                self._clear_status(self.addr)
                self.last_report = time.ticks_ms()
            elif time.ticks_ms() - self.last_report <= RELEASE_MS:
                return  # nothing new
        except OSError as e:
            print("GT911 read error:", e)
            return
        if point is not None and self.point is None:
            self.event_flag = True
            self.irq_point = point
        self.point = point

    def current_point(self):
        """If touch is pressed, returns x and y points"""
        self._poll()
        return self.point

    def event(self):
        """Returns True once for each touch"""
        self._poll()
        flag = self.event_flag
        self.event_flag = False
        return flag

    def threshold(self, value):
        """The sensitivity is part of a configuration that the controller keeps when
        turned off, so it stays as the maker of the board set it"""


touch_control = GT911Polled()
