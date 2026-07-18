"""Minimal BME680 driver for MicroPython (I2C, forced mode, no gas measurement).

Register map and integer compensation formulas follow the Bosch BME680
datasheet. Structure is based on https://github.com/pimoroni/bme680-python
with the gas/heater support stripped out.

The class only needs an object with `readfrom_mem` / `writeto_mem`
(machine.I2C compatible), so it can also run under CPython for tests.
"""

try:
    from time import sleep_ms
except ImportError:  # CPython (unit tests)
    from time import sleep

    def sleep_ms(ms):
        sleep(ms / 1000)

CHIP_ID = 0x61

I2C_ADDR_PRIMARY = 0x76
I2C_ADDR_SECONDARY = 0x77

_REG_FIELD_0 = 0x1D
_REG_CTRL_GAS_0 = 0x70
_REG_CTRL_GAS_1 = 0x71
_REG_CTRL_HUM = 0x72
_REG_CTRL_MEAS = 0x74
_REG_CONFIG = 0x75
_REG_COEFF_1 = 0x89  # 25 bytes
_REG_COEFF_2 = 0xE1  # 16 bytes
_REG_CHIP_ID = 0xD0
_REG_SOFT_RESET = 0xE0

_SOFT_RESET_CMD = 0xB6
_DISABLE_HEATER = 0x08

_OS_2X = 0b010
_OS_4X = 0b011
_OS_8X = 0b100
_FILTER_SIZE_3 = 0b010

_MODE_MSK = 0x03
_MODE_FORCED = 0x01
_NEW_DATA_MSK = 0x80


def _s8(v):
    return v - 256 if v > 127 else v


def _s16(lsb, msb):
    v = (msb << 8) | lsb
    return v - 65536 if v > 32767 else v


def _u16(lsb, msb):
    return (msb << 8) | lsb


class BME680:
    def __init__(self, i2c, address=I2C_ADDR_PRIMARY):
        self._i2c = i2c
        self._addr = address

        chip_id = self._read(_REG_CHIP_ID, 1)[0]
        if chip_id != CHIP_ID:
            raise RuntimeError(
                "BME680 not found at 0x%02x (chip id 0x%02x)" % (address, chip_id)
            )

        self._write(_REG_SOFT_RESET, _SOFT_RESET_CMD)
        sleep_ms(10)

        self._read_calibration()

        # Oversampling: humidity x2, temperature x8, pressure x4 (sleep mode)
        self._write(_REG_CTRL_HUM, _OS_2X)
        self._ctrl_meas = (_OS_8X << 5) | (_OS_4X << 2)
        self._write(_REG_CTRL_MEAS, self._ctrl_meas)
        self._write(_REG_CONFIG, _FILTER_SIZE_3 << 2)

        # Gas measurement is not used: heater off, run_gas disabled
        self._write(_REG_CTRL_GAS_0, _DISABLE_HEATER)
        self._write(_REG_CTRL_GAS_1, 0x00)

        self._t_fine = 0

    def _read(self, reg, length):
        return self._i2c.readfrom_mem(self._addr, reg, length)

    def _write(self, reg, value):
        self._i2c.writeto_mem(self._addr, reg, bytes([value]))

    def _read_calibration(self):
        coeff = bytes(self._read(_REG_COEFF_1, 25)) + bytes(self._read(_REG_COEFF_2, 16))

        self.par_t1 = _u16(coeff[33], coeff[34])
        self.par_t2 = _s16(coeff[1], coeff[2])
        self.par_t3 = _s8(coeff[3])

        self.par_p1 = _u16(coeff[5], coeff[6])
        self.par_p2 = _s16(coeff[7], coeff[8])
        self.par_p3 = _s8(coeff[9])
        self.par_p4 = _s16(coeff[11], coeff[12])
        self.par_p5 = _s16(coeff[13], coeff[14])
        self.par_p6 = _s8(coeff[16])
        self.par_p7 = _s8(coeff[15])
        self.par_p8 = _s16(coeff[19], coeff[20])
        self.par_p9 = _s16(coeff[21], coeff[22])
        self.par_p10 = coeff[23]

        self.par_h1 = (coeff[27] << 4) | (coeff[26] & 0x0F)
        self.par_h2 = (coeff[25] << 4) | (coeff[26] >> 4)
        self.par_h3 = _s8(coeff[28])
        self.par_h4 = _s8(coeff[29])
        self.par_h5 = _s8(coeff[30])
        self.par_h6 = coeff[31]
        self.par_h7 = _s8(coeff[32])

    def read(self):
        """Trigger a forced-mode measurement and return
        (temperature_c, pressure_hpa, humidity_pct)."""
        self._write(_REG_CTRL_MEAS, self._ctrl_meas | _MODE_FORCED)

        for _ in range(10):
            sleep_ms(10)
            data = self._read(_REG_FIELD_0, 10)
            if data[0] & _NEW_DATA_MSK:
                break
        else:
            raise RuntimeError("BME680: measurement timed out")

        adc_pres = (data[2] << 12) | (data[3] << 4) | (data[4] >> 4)
        adc_temp = (data[5] << 12) | (data[6] << 4) | (data[7] >> 4)
        adc_hum = (data[8] << 8) | data[9]

        temperature = self._calc_temperature(adc_temp)  # 0.01 degC
        pressure = self._calc_pressure(adc_pres)  # Pa
        humidity = self._calc_humidity(adc_hum)  # 0.001 %

        return temperature / 100, pressure / 100, humidity / 1000

    # Integer compensation formulas from the Bosch BME680 datasheet.

    def _calc_temperature(self, adc):
        var1 = (adc >> 3) - (self.par_t1 << 1)
        var2 = (var1 * self.par_t2) >> 11
        var3 = ((var1 >> 1) * (var1 >> 1)) >> 12
        var3 = (var3 * (self.par_t3 << 4)) >> 14
        self._t_fine = var2 + var3
        return ((self._t_fine * 5) + 128) >> 8

    def _calc_pressure(self, adc):
        var1 = (self._t_fine >> 1) - 64000
        var2 = ((((var1 >> 2) * (var1 >> 2)) >> 11) * self.par_p6) >> 2
        var2 = var2 + ((var1 * self.par_p5) << 1)
        var2 = (var2 >> 2) + (self.par_p4 << 16)
        var1 = (((((var1 >> 2) * (var1 >> 2)) >> 13) * (self.par_p3 << 5)) >> 3) + (
            (self.par_p2 * var1) >> 1
        )
        var1 = var1 >> 18
        var1 = ((32768 + var1) * self.par_p1) >> 15
        pressure = 1048576 - adc
        pressure = (pressure - (var2 >> 12)) * 3125
        if pressure >= (1 << 30):
            pressure = (pressure // var1) << 1
        else:
            pressure = (pressure << 1) // var1
        var1 = (self.par_p9 * (((pressure >> 3) * (pressure >> 3)) >> 13)) >> 12
        var2 = ((pressure >> 2) * self.par_p8) >> 13
        var3 = (
            (pressure >> 8) * (pressure >> 8) * (pressure >> 8) * self.par_p10
        ) >> 17
        return pressure + ((var1 + var2 + var3 + (self.par_p7 << 7)) >> 4)

    def _calc_humidity(self, adc):
        temp_scaled = ((self._t_fine * 5) + 128) >> 8
        var1 = (adc - (self.par_h1 * 16)) - (
            ((temp_scaled * self.par_h3) // 100) >> 1
        )
        var2 = (
            self.par_h2
            * (
                ((temp_scaled * self.par_h4) // 100)
                + (((temp_scaled * ((temp_scaled * self.par_h5) // 100)) >> 6) // 100)
                + (1 << 14)
            )
        ) >> 10
        var3 = var1 * var2
        var4 = self.par_h6 << 7
        var4 = (var4 + ((temp_scaled * self.par_h7) // 100)) >> 4
        var5 = ((var3 >> 14) * (var3 >> 14)) >> 10
        var6 = (var5 * var4) >> 1
        humidity = (((var3 + var6) >> 10) * 1000) >> 12
        if humidity > 100000:
            humidity = 100000
        elif humidity < 0:
            humidity = 0
        return humidity
