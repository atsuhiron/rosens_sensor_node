# CLAUDE.md

## プロジェクト概要

Raspberry Pi Pico 2 W + BME680 で温度・湿度・気圧を測定し、1 分間隔でサーバへ
JSON を HTTP POST する MicroPython センサーノード。常時給電運用のため
deepsleep は使わず、通常ループ + Wi-Fi 自動再接続 + 連続 10 回失敗で
`machine.reset()` による自己復旧という設計。

## 構成

- `src/` — デバイスに書き込むファイル一式(MicroPython)
  - `bme680.py` — 自作 BME680 ドライバ。[pimoroni/bme680-python](https://github.com/pimoroni/bme680-python)
    を参考に Bosch データシートの整数補償式を移植。**ガス測定は意図的に省略**
    (ヒーターも無効化)、forced mode のみ。`machine` を import せず、
    `readfrom_mem`/`writeto_mem` を持つオブジェクトを受け取る設計なので
    CPython でもテスト可能
  - `wifi.py` — Wi-Fi 接続・再接続ヘルパー
  - `main.py` — エントリポイント。測定 → POST のループ
  - `config.py.example` — 設定テンプレート。実体の `config.py` は
    **gitignore 済み**(Wi-Fi 認証情報を含むため。コミットしないこと)
- `tests/test_bme680.py` — fake I2C による CPython 上のユニットテスト
- `deploy.bat` — mpremote でデバイスへ転送するスクリプト

## コマンド

```
python -m pytest tests/    # ユニットテスト(要 pip install pytest)
deploy.bat                 # デバイスへ転送(要 pip install mpremote、src/config.py)
mpremote repl              # デバイスのログ確認
```

この環境の Python は pyenv-win 管理。バージョン未設定のため
`PYENV_VERSION=3.12.2` を付けて実行する(pytest は 3.12.2 にインストール済み)。

## 規約・注意点

- **README は日英 2 本立て**: `README.md`(英語)と `README.ja.md`(日本語)。
  内容は同一に保つこと。片方だけ更新しない
- ペイロードのキーは `sensor_id`(旧 `device_id` からリネーム済み)。
  設定側は `SENSOR_ID`
- ペイロードは `sensor_id` / `temperature` / `humidity` / `pressure` /
  `uptime_s`(int)の 5 キー(サーバの `/register` API に POST)。
  タイムスタンプは含めない。Pico の RTC は電源断で消えるため
  サーバ側で受信時刻を付与する想定(`uptime_s` は参考情報)
- `src/` のコードは MicroPython 対象。CPython 専用の構文・ライブラリを
  持ち込まない。CPython との差異は try/except import で吸収する
  (例: `bme680.py` の `sleep_ms`、`main.py` の `requests`/`urequests`)
- ドライバの補償計算を変更したら必ず `tests/` を実行する。
  ゴールデン値(24.99°C / 1002.31 hPa / 47.715%)は Bosch 整数補償式で
  計算した回帰テスト用の値
- I2C デフォルト: I2C0, SDA=GP4, SCL=GP5, アドレス 0x76(config で変更可)
