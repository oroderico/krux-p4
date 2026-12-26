import pytest

STATUS, POINT = 0x814E, 0x8150


class FakeBus:
    """An I2C bus with a GT911"""

    def __init__(self, addr=0x5D):
        self.addr = addr
        self.regs = {STATUS: b"\x00"}
        self.written = []

    def readfrom_mem(self, addr, reg, count, mem_size=8):
        assert mem_size == 16
        if addr != self.addr:
            raise OSError(19)
        return self.regs[reg][:count]

    def writeto_mem(self, addr, reg, value, mem_size=8):
        assert mem_size == 16
        if addr != self.addr:
            raise OSError(19)
        self.written.append((reg, value))
        self.regs[reg] = bytes([value])

    def report(self, *point):
        """What the controller tells, a point on the panel or that nothing touches it"""
        self.regs[STATUS] = b"\x81" if point else b"\x80"
        if point:
            x, y = point
            self.regs[POINT] = bytes([x & 255, x >> 8, y & 255, y >> 8])


@pytest.fixture
def driver(mocker, wave_43):
    from krux.touchscreens import gt911_polled

    clock = mocker.patch.object(gt911_polled, "time")
    clock.ticks_ms.return_value = 1000
    bus = FakeBus()
    mocker.patch.object(gt911_polled, "i2c_bus", bus)
    touch = gt911_polled.GT911Polled()
    touch.activate()
    return touch, bus, clock


@pytest.mark.parametrize("addr", [0x5D, 0x14])
def test_finds_either_address(mocker, wave_43, addr):
    from krux.touchscreens import gt911_polled

    mocker.patch.object(gt911_polled, "i2c_bus", FakeBus(addr))
    touch = gt911_polled.GT911Polled()
    touch.activate()
    assert touch.addr == addr


def test_without_controller(mocker, wave_43):
    from krux.touchscreens import gt911_polled

    mocker.patch.object(gt911_polled, "i2c_bus", FakeBus(0x30))
    touch = gt911_polled.GT911Polled()
    touch.activate()
    assert touch.current_point() is None
    assert not touch.event()


def test_drops_old_touch(mocker, wave_43):
    from krux.touchscreens import gt911_polled

    bus = FakeBus()
    bus.report(100, 100)
    mocker.patch.object(gt911_polled, "i2c_bus", bus)
    touch = gt911_polled.GT911Polled()
    touch.activate()
    assert not touch.event()


def test_one_event_per_touch(driver):
    touch, bus, _ = driver
    assert not touch.event()
    bus.report(479, 799)
    assert touch.event()
    assert touch.irq_point == (319, 532)  # on the screen Krux draws on
    assert touch.current_point() == (319, 532)  # nothing new
    bus.report(240, 300)
    assert not touch.event()
    assert touch.current_point() == (160, 200)
    bus.report()
    assert touch.current_point() is None
    bus.report(0, 0)
    assert touch.current_point() == (0, 0)
    assert touch.event()


def test_lost_release(driver):
    touch, bus, clock = driver
    bus.report(30, 30)
    assert touch.current_point() == (20, 20)
    clock.ticks_ms.return_value += 100
    assert touch.current_point() == (20, 20)
    clock.ticks_ms.return_value += 1
    assert touch.current_point() is None


def test_read_error(mocker, driver):
    touch, bus, _ = driver
    bus.report(30, 30)
    mocker.patch.object(bus, "readfrom_mem", side_effect=OSError(5))
    assert touch.current_point() is None
    assert not touch.event()


def test_only_writes_the_status(driver):
    """Its configuration would be kept with the power off"""
    touch, bus, _ = driver
    touch.threshold(70)
    bus.report(1, 1)
    touch.event()
    assert set(bus.written) == {(STATUS, 0)}
