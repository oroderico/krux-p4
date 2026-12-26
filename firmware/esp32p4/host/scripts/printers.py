# A test QR code sent to a thermal printer and to a CNC, both imitated here


def steps():
    import qrcode
    import umachine
    from board import config
    from krux.krux_settings import Settings
    from krux.printers import create_printer

    title = "Krux Printer Test QR"
    printer = Settings().hardware.printer
    received = bytearray()

    def thermal(data):
        received.extend(data)

    def grbl(data):
        received.extend(data)
        if received.endswith(b"$I\n"):
            return b"[VER:1.1h.20190825:]\n[OPT:V,15,128]\nok\n"
        return b"ok\n" if data == b"\n" else b""

    def print_test():
        received[:] = b""
        user.choose("Print Test QR")
        yield
        user.tap(160, 200)  # leaves the QR code
        yield
        user.choose("Yes")
        yield

    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    for label in ("Tools", "Device Tests"):
        user.choose(label)
        yield

    printer.driver = "thermal/adafruit"
    umachine.UART.device = thermal
    yield from print_test()
    if not config["board_info"]["FREE_PINS"]:
        user.expect("ValueError")
        assert umachine.UART.opened is None
        return
    assert umachine.UART.opened == (2, 9600, 32, 33), umachine.UART.opened
    start = received.find(b"\x1dv0\x03")
    assert bytes(received[:start]) == title.encode() + b"\n\n", bytes(received[:start])
    width, height = received[start + 4], received[start + 6]
    rows = received[start + 8 : start + 8 + width * height]
    assert len(rows) == width * height
    code = qrcode.encode(title)
    size = 0
    while size * size < len(code) * 8 - 7:
        size += 1
    scale = height // size
    assert scale > 1 and height == size * scale, (height, size)
    for y in range(height):
        for x in range(size * scale):
            printed = rows[y * width + x // 8] >> (7 - x % 8) & 1
            module = y // scale * size + x // scale
            assert printed == code[module >> 3] >> (module % 8) & 1, (x, y)

    printer.driver = "cnc/grbl"
    umachine.UART.device = grbl
    received[:] = b""
    # Not from the menu: Krux's CNC drivers refuse the title of its test QR code
    on_feed, umachine.WDT.on_feed = umachine.WDT.on_feed, None
    create_printer().print_qr_code(code)
    umachine.WDT.on_feed = on_feed
    assert umachine.UART.opened == (2, 115200, 32, 33), umachine.UART.opened
    lines = bytes(received).decode().split("\n")
    assert lines[0] == "$I" and len([l for l in lines if l.startswith("G1")]) > 100

    # The radio chip hangs from pin 54, the backlight from 28
    for tx, rx in ((54, 33), (32, 28), (35, 33), (10000, 33), (32, 32)):
        printer.driver = "thermal/adafruit"
        printer.thermal.adafruit.tx_pin = tx
        printer.thermal.adafruit.rx_pin = rx
        umachine.UART.opened = None
        yield from print_test()
        user.expect("ValueError")
        assert umachine.UART.opened is None
        user.shot("bad-pin")
        user.tap(160, 200)
        yield
