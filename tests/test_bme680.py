"""Unit tests for the BME680 driver, run under CPython with a fake I2C bus."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

import bme680

# Plausible calibration parameters for a real sensor
CALIBRATION = dict(
    t1=26136, t2=26591, t3=3,
    p1=36266, p2=-10358, p3=88, p4=7385, p5=-119, p6=30, p7=46,
    p8=-3241, p9=-2557, p10=30,
    h1=741, h2=1024, h3=0, h4=45, h5=20, h6=120, h7=-100,
)

# Raw ADC readings chosen to represent a normal indoor environment
ADC_TEMP = 497000
ADC_PRES = 348000
ADC_HUM = 21000


class FakeI2C:
    def __init__(self, regs):
        self.regs = dict(regs)
        self.writes = []

    def readfrom_mem(self, addr, reg, length):
        return bytes(self.regs.get(reg + i, 0) for i in range(length))

    def writeto_mem(self, addr, reg, buf):
        self.writes.append((reg, bytes(buf)))
        for i, b in enumerate(bytes(buf)):
            self.regs[reg + i] = b


def _u16le(v):
    return [v & 0xFF, (v >> 8) & 0xFF]


def _s16le(v):
    return _u16le(v & 0xFFFF)


def _s8(v):
    return v & 0xFF


def build_coeff(c):
    """Encode named calibration parameters into the 41-byte coefficient
    layout the driver reads from registers 0x89 and 0xE1."""
    coeff = [0] * 41
    coeff[1:3] = _s16le(c["t2"])
    coeff[3] = _s8(c["t3"])
    coeff[5:7] = _u16le(c["p1"])
    coeff[7:9] = _s16le(c["p2"])
    coeff[9] = _s8(c["p3"])
    coeff[11:13] = _s16le(c["p4"])
    coeff[13:15] = _s16le(c["p5"])
    coeff[15] = _s8(c["p7"])
    coeff[16] = _s8(c["p6"])
    coeff[19:21] = _s16le(c["p8"])
    coeff[21:23] = _s16le(c["p9"])
    coeff[23] = c["p10"]
    coeff[25] = c["h2"] >> 4
    coeff[26] = ((c["h2"] & 0x0F) << 4) | (c["h1"] & 0x0F)
    coeff[27] = c["h1"] >> 4
    coeff[28] = _s8(c["h3"])
    coeff[29] = _s8(c["h4"])
    coeff[30] = _s8(c["h5"])
    coeff[31] = c["h6"]
    coeff[32] = _s8(c["h7"])
    coeff[33:35] = _u16le(c["t1"])
    return coeff


def field_data(adc_temp, adc_pres, adc_hum):
    """Encode raw ADC values into field-0 registers (0x1D..0x26)."""
    return {
        0x1D: 0x80,  # new_data flag
        0x1F: adc_pres >> 12,
        0x20: (adc_pres >> 4) & 0xFF,
        0x21: (adc_pres & 0x0F) << 4,
        0x22: adc_temp >> 12,
        0x23: (adc_temp >> 4) & 0xFF,
        0x24: (adc_temp & 0x0F) << 4,
        0x25: adc_hum >> 8,
        0x26: adc_hum & 0xFF,
    }


def make_fake_i2c(chip_id=0x61):
    regs = {0xD0: chip_id}
    coeff = build_coeff(CALIBRATION)
    for i in range(25):
        regs[0x89 + i] = coeff[i]
    for i in range(16):
        regs[0xE1 + i] = coeff[25 + i]
    regs.update(field_data(ADC_TEMP, ADC_PRES, ADC_HUM))
    return FakeI2C(regs)


def test_chip_id_mismatch_raises():
    with pytest.raises(RuntimeError, match="chip id"):
        bme680.BME680(make_fake_i2c(chip_id=0x58))


def test_calibration_parsing_round_trip():
    dev = bme680.BME680(make_fake_i2c())
    for name, expected in CALIBRATION.items():
        assert getattr(dev, "par_" + name) == expected, name


def test_init_disables_gas_heater():
    fake = make_fake_i2c()
    bme680.BME680(fake)
    assert (0x70, b"\x08") in fake.writes  # heater off
    assert (0x71, b"\x00") in fake.writes  # run_gas disabled


def test_read_returns_expected_values():
    dev = bme680.BME680(make_fake_i2c())
    temperature, pressure, humidity = dev.read()
    # Golden values computed with the Bosch integer compensation formulas
    assert temperature == pytest.approx(24.99, abs=0.01)
    assert pressure == pytest.approx(1002.31, abs=0.01)
    assert humidity == pytest.approx(47.715, abs=0.001)


def test_read_output_ranges_are_sane():
    dev = bme680.BME680(make_fake_i2c())
    temperature, pressure, humidity = dev.read()
    assert 15 <= temperature <= 35
    assert 900 <= pressure <= 1100
    assert 20 <= humidity <= 80


def test_humidity_is_clamped():
    dev = bme680.BME680(make_fake_i2c())
    dev._calc_temperature(ADC_TEMP)
    assert dev._calc_humidity(0xFFFF) == 100000
    assert dev._calc_humidity(0) == 0


def test_measurement_timeout_raises():
    fake = make_fake_i2c()
    dev = bme680.BME680(fake)
    fake.regs[0x1D] = 0x00  # new_data never set
    with pytest.raises(RuntimeError, match="timed out"):
        dev.read()
