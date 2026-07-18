"""Sensor node entry point: read BME680 periodically and POST JSON to a server."""

import time

import machine

import wifi
from bme680 import BME680

try:
    import requests
except ImportError:
    import urequests as requests

try:
    import config
except ImportError:
    raise SystemExit(
        "config.py not found: copy config.py.example to config.py, "
        "edit it, and copy it to the device"
    )

# Give up and reset after this many consecutive failures (sensor or network)
MAX_CONSECUTIVE_FAILURES = 10


def blink(led, times, on_ms=50, off_ms=100):
    for _ in range(times):
        led.on()
        time.sleep_ms(on_ms)
        led.off()
        time.sleep_ms(off_ms)


def send(payload):
    response = requests.post(config.SERVER_URL, json=payload, timeout=10)
    try:
        if response.status_code >= 300:
            raise RuntimeError("server returned HTTP %d" % response.status_code)
    finally:
        response.close()


def main():
    led = machine.Pin("LED", machine.Pin.OUT)

    i2c = machine.I2C(
        config.I2C_ID,
        sda=machine.Pin(config.I2C_SDA_PIN),
        scl=machine.Pin(config.I2C_SCL_PIN),
        freq=100_000,
    )
    sensor = BME680(i2c, address=config.BME680_ADDRESS)

    wifi.connect(config.WIFI_SSID, config.WIFI_PASSWORD)

    boot_time = time.time()
    failures = 0
    next_send = time.ticks_ms()

    while True:
        try:
            wifi.ensure_connected(config.WIFI_SSID, config.WIFI_PASSWORD)
            temperature, pressure, humidity = sensor.read()
            payload = {
                "sensor_id": config.SENSOR_ID,
                "temperature": temperature,
                "humidity": humidity,
                "pressure": pressure,
                "uptime_s": int(time.time() - boot_time),
            }
            send(payload)
            print(
                "sent: %.2f degC, %.2f hPa, %.2f %%"
                % (temperature, pressure, humidity)
            )
            failures = 0
            blink(led, 1)
        except Exception as exc:
            failures += 1
            print("error (%d/%d): %r" % (failures, MAX_CONSECUTIVE_FAILURES, exc))
            blink(led, 5)
            if failures >= MAX_CONSECUTIVE_FAILURES:
                print("too many consecutive failures, resetting")
                time.sleep_ms(1000)
                machine.reset()

        next_send = time.ticks_add(next_send, config.SEND_INTERVAL_S * 1000)
        delay = time.ticks_diff(next_send, time.ticks_ms())
        if delay > 0:
            time.sleep_ms(delay)
        else:
            # Fell behind schedule (e.g. long reconnect); start a fresh cycle
            next_send = time.ticks_ms()


main()
