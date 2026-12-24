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
"""The K210 routes its peripherals to pins with a matrix (FPIOA) that Krux sets up
through this module. Here it only remembers which pin each function was given."""


class FPIOA:
    """Function names. The values only have to be distinct"""

    GPIOHS0 = 0
    GPIOHS1 = 1
    GPIOHS2 = 2
    GPIOHS21 = 21
    GPIOHS22 = 22
    GPIO3 = 35
    UART2_TX = 64
    UART2_RX = 65


class fm:  # pylint: disable=C0103
    """FPIOA manager"""

    fpioa = FPIOA
    _pins = {}

    @staticmethod
    def register(pin, function, force=True):
        """Assigns a pin to a function"""
        # pylint: disable=unused-argument
        fm._pins[function] = pin

    @staticmethod
    def get_pin_by_function(function):
        """Returns the pin assigned to a function"""
        return fm._pins.get(function)
