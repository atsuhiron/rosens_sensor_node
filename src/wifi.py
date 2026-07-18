"""Wi-Fi connection helpers for Raspberry Pi Pico W / Pico 2 W."""

import network
import time

_wlan = None


def connect(ssid, password, timeout_s=30):
    """Connect to the given AP and return the WLAN object.

    Raises RuntimeError if the connection is not established within
    timeout_s seconds.
    """
    global _wlan
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(ssid, password)
        deadline = time.ticks_add(time.ticks_ms(), timeout_s * 1000)
        while not wlan.isconnected():
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise RuntimeError(
                    "Wi-Fi connect timed out (status=%d)" % wlan.status()
                )
            time.sleep_ms(200)
    _wlan = wlan
    print("Wi-Fi connected:", wlan.ifconfig()[0])
    return wlan


def ensure_connected(ssid, password, timeout_s=30):
    """Reconnect if the link dropped; call this once per loop iteration."""
    if _wlan is not None and _wlan.isconnected():
        return _wlan
    if _wlan is not None:
        try:
            _wlan.disconnect()
        except OSError:
            pass
    return connect(ssid, password, timeout_s)
