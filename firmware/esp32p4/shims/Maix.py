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
"""The part of MaixPy's Maix module that Krux uses"""

from umachine import Pin
from fpioa_manager import fm, FPIOA


class GPIO:
    """A pin, chosen by the function that fm.register() gave it"""

    GPIOHS0 = FPIOA.GPIOHS0
    GPIOHS1 = FPIOA.GPIOHS1
    GPIOHS2 = FPIOA.GPIOHS2
    GPIOHS21 = FPIOA.GPIOHS21
    GPIOHS22 = FPIOA.GPIOHS22
    GPIO3 = FPIOA.GPIO3

    IN = Pin.IN
    OUT = Pin.OUT
    PULL_NONE = None
    PULL_UP = Pin.PULL_UP
    PULL_DOWN = Pin.PULL_DOWN
    IRQ_FALLING = Pin.IRQ_FALLING
    IRQ_RISING = Pin.IRQ_RISING
    IRQ_BOTH = Pin.IRQ_FALLING | Pin.IRQ_RISING

    def __init__(self, function, mode, pull=None):
        self._pin = Pin(fm.get_pin_by_function(function), mode, pull)

    def value(self, *args):
        """Reads or sets the level"""
        return self._pin.value(*args)

    def irq(self, handler, trigger):
        """Calls handler with this object on each trigger"""
        self._pin.irq(lambda _: handler(self), trigger)
