# rosens_sensor_node

[English README is here](README.md)

Raspberry Pi Pico 2 W + BME680 で温度・湿度・気圧を測定し、1 分間隔で
サーバへ JSON を HTTP POST する MicroPython センサーノード。

- BME680 ドライバは自作([src/bme680.py](src/bme680.py))。
  [pimoroni/bme680-python](https://github.com/pimoroni/bme680-python) を参考に、
  Bosch データシートの整数補償式を `machine.I2C` 向けに移植したもの
  (ガス測定は省略、forced mode のみ)。
- 常時給電運用を想定。deepsleep は使わず通常ループで動作し、
  Wi-Fi 切断時は自動再接続、連続 10 回失敗で `machine.reset()` により自己復旧する。

## 配線 (I2C)

| BME680 breakout | Pico 2 W          |
|-----------------|-------------------|
| VCC (2-6V)      | 3V3 (pin 36)      |
| GND             | GND (pin 38 など) |
| SDA             | GP4 (pin 6)       |
| SCL             | GP5 (pin 7)       |

I2C アドレスはデフォルト `0x76`(Pimoroni breakout)。基板によっては `0x77`。
ピン・アドレスは `config.py` で変更できる。

## セットアップ

1. Pico 2 W に [MicroPython firmware](https://micropython.org/download/RPI_PICO2_W/) を書き込む
2. 設定ファイルを作成:

   ```
   copy src\config.py.example src\config.py
   ```

   `src/config.py` を編集して Wi-Fi の SSID/パスワード、サーバ URL などを設定する
   (`config.py` は gitignore 済みなのでリポジトリには入らない)。
3. デバイスへ転送([uv](https://docs.astral.sh/uv/) が必要。
   `mpremote` は自動で取得される):

   ```
   deploy.bat
   ```

   または手動で:

   ```
   uv run mpremote cp src/bme680.py src/wifi.py src/main.py src/config.py :
   ```

4. リセット(または `uv run mpremote reset`)すると `main.py` が自動起動する。
   ログを見るには `uv run mpremote repl`。

## 送信データ

`SERVER_URL` に対して以下の JSON を POST する。タイムスタンプは
Pico の RTC が電源断で消えるため、サーバ側で受信時刻を付与する想定。

```json
{
  "sensor_id": "pico-01",
  "temperature": 25.12,
  "humidity": 47.7,
  "pressure": 1002.3,
  "uptime_s": 3600
}
```

単位: temperature = °C, humidity = %RH, pressure = hPa, uptime_s = 起動からの秒数(int)。

動作確認用の簡易受信サーバ:

```python
# receiver.py — python receiver.py で起動 (port 8000)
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

## LED インジケータ

| パターン         | 意味                     |
|------------------|--------------------------|
| 1 回点滅         | 送信成功                 |
| 5 回速い点滅     | エラー(次周期に再試行) |

## テスト

ドライバの補償計算・キャリブレーションのパースは CPython 上でテストできる:

```
uv run pytest tests/
```
