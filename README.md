# rosens_sensor_node

[日本語版 README はこちら](README.ja.md)

A MicroPython sensor node for the Raspberry Pi Pico 2 W + BME680 that measures
temperature, humidity, and pressure and sends them to a server as JSON via
HTTP POST every minute.

- The BME680 driver is written from scratch ([src/bme680.py](src/bme680.py)),
  based on [pimoroni/bme680-python](https://github.com/pimoroni/bme680-python):
  a port of the Bosch datasheet's integer compensation formulas to
  `machine.I2C` (gas measurement omitted, forced mode only).
- Designed for always-on power. It runs a plain loop instead of deepsleep,
  reconnects automatically when Wi-Fi drops, and self-recovers via
  `machine.reset()` after 10 consecutive failures.

## Wiring (I2C)

| BME680 breakout | Pico 2 W           |
|-----------------|--------------------|
| VCC (2-6V)      | 3V3 (pin 36)       |
| GND             | GND (e.g. pin 38)  |
| SDA             | GP4 (pin 6)        |
| SCL             | GP5 (pin 7)        |

The default I2C address is `0x76` (Pimoroni breakout); some boards use `0x77`.
Pins and address can be changed in `config.py`.

## Setup

1. Flash the [MicroPython firmware](https://micropython.org/download/RPI_PICO2_W/)
   onto the Pico 2 W
2. Create the config file:

   ```
   copy src\config.py.example src\config.py
   ```

   Edit `src/config.py` with your Wi-Fi SSID/password, server URL, etc.
   (`config.py` is gitignored, so it never ends up in the repository.)
3. Copy the files to the device (requires [uv](https://docs.astral.sh/uv/);
   it fetches `mpremote` automatically):

   ```
   deploy.bat
   ```

   or manually:

   ```
   uv run mpremote cp src/bme680.py src/wifi.py src/main.py src/config.py :
   ```

4. After a reset (or `uv run mpremote reset`), `main.py` starts automatically.
   Use `uv run mpremote repl` to watch the logs.

## Payload

The node POSTs the following JSON to `SERVER_URL`. Since the Pico's RTC is
lost on power-down, the server is expected to attach the timestamp on receipt.

```json
{
  "sensor_id": "pico-01",
  "temperature": 25.12,
  "humidity": 47.7,
  "pressure": 1002.3,
  "uptime_s": 3600
}
```

Units: temperature = °C, humidity = %RH, pressure = hPa,
uptime_s = seconds since boot (int).

A minimal receiver for testing:

```python
# receiver.py — start with: python receiver.py (port 8000)
from http.server import BaseHTTPRequestHandler, HTTPServer
import json

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers["Content-Length"])
        print(json.loads(self.rfile.read(length)))
        self.send_response(200)
        self.end_headers()

HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
```

## LED indicator

| Pattern        | Meaning                        |
|----------------|--------------------------------|
| 1 blink        | Sent successfully              |
| 5 fast blinks  | Error (retries on next cycle)  |

## Tests

The driver's compensation math and calibration parsing can be tested on
CPython:

```
uv run pytest tests/
```
