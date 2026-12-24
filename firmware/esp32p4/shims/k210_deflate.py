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
"""The deflate module as in the K210 firmware, on top of MicroPython's.

There, streams have no header and a 1 KB window unless told otherwise, and
decompressed data is limited, against small inputs that expand to fill the
memory. _boot.py puts this module in the place of the native one.
"""

import deflate
from deflate import AUTO, RAW, ZLIB, GZIP

DEFAULT_WBITS = 10
MAX_DECOMPRESSED_SIZE = 100 * 1024


class DeflateIO:
    """Compresses what is written to a stream, or decompresses what it holds"""

    def __init__(self, stream, fmt=RAW, wbits=DEFAULT_WBITS, close=False):
        self._io = deflate.DeflateIO(stream, fmt, wbits, close)
        self._remaining = MAX_DECOMPRESSED_SIZE

    def read(self, size=-1):
        """Decompresses up to size bytes, or everything"""
        # One byte past the limit tells a stream that ends there from a longer one
        limit = self._remaining + 1
        data = self._io.read(limit if size < 0 else min(size, limit))
        if len(data) > self._remaining:
            raise ValueError("decompressed data exceeds size limit")
        self._remaining -= len(data)
        return data

    def write(self, data):
        """Compresses data"""
        return self._io.write(data)

    def close(self):
        """Ends the compressed stream"""
        self._io.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
