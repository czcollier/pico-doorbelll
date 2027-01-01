# Unified MicroPython entrypoint for Pico Doorbell (Striker & Sensor nodes).
#
# Uses `pico_wifi_ota` (`WifiManager`, `StatusLED`, `HoldButton`) for captive portal
# Wi-Fi configuration and unified status LED patterns, paired with `ota_multi` for
# safe multi-file Firestore OTA updates and `cloud_sync` for live tuning & telemetry.

import json
from machine import Pin

from pico_wifi_ota import HoldButton, StatusLED, WifiManager

import cloud_sync
import ota_multi
import sensor_node
import striker_node

SETTINGS_PATH = "settings.json"
WIFI_CONFIG_PATH = "wifi.json"
SETUP_BTN_HOLD_MS = 2000


def load_settings(path=SETTINGS_PATH):
    try:
        with open(path, "r") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception as exc:
        print("settings: using defaults (" + str(exc) + ")")
    return {}


def run():
    cfg = load_settings()
    role = str(cfg.get("role", "striker")).strip().lower()
    is_striker = role != "sensor"
    role = "striker" if is_striker else "sensor"

    # Immediately force solenoid GPIO LOW before boot flash or Wi-Fi init
    solenoid = Pin(striker_node.SOLENOID_PIN, Pin.OUT, value=0) if is_striker else None

    rgb_pin = cfg.get("rgb_led_pin", None)
    rgb_order = cfg.get("rgb_led_order", "RGB")
    rgb_brightness = cfg.get("rgb_led_brightness", 0.25)
    setup_btn_pin = cfg.get("setup_btn_pin", None)

    led = StatusLED(
        onboard=True,
        rgb_pin=rgb_pin,
        rgb_order=rgb_order,
        brightness=rgb_brightness,
    )
    setup_btn = (
        HoldButton(pin_num=setup_btn_pin, hold_ms=SETUP_BTN_HOLD_MS)
        if setup_btn_pin is not None
        else None
    )

    # Identical boot flash cadence to pico-anemometer & spyder-fbv-bt
    led.boot_flash(count=3, period_ms=400)

    default_ap = (
        "PicoDoorbell-Striker-Setup" if is_striker else "PicoDoorbell-Sensor-Setup"
    )
    ap_ssid = cfg.get("ap_ssid") or default_ap

    wifi_mgr = WifiManager(
        WIFI_CONFIG_PATH,
        ap_ssid=ap_ssid,
        portal_on_boot_fail=True,
        pairing_enabled=False,
    )
    wifi_mgr.start(force_portal=(setup_btn.is_pressed() if setup_btn else False))

    # Disable CYW43 power-saving immediately so UDP latency stays <500ms
    try:
        wifi_mgr.wlan.config(pm=0xA11140)
    except Exception:
        pass

    ota_updater = ota_multi.FirestoreOTA.from_wifi_config(wifi_mgr.config)
    cloud = cloud_sync.CloudSync.from_wifi_config(wifi_mgr.config, role=role)

    # Disarm multi-file boot.py rollback guard once core services initialized cleanly
    ota_multi.confirm_boot()

    if is_striker:
        striker_node.main_loop(
            wifi_mgr=wifi_mgr,
            ota_updater=ota_updater,
            cloud=cloud,
            led=led,
            setup_btn=setup_btn,
            solenoid=solenoid,
        )
    else:
        sensor_node.main_loop(
            wifi_mgr=wifi_mgr,
            ota_updater=ota_updater,
            cloud=cloud,
            led=led,
            setup_btn=setup_btn,
        )


if __name__ == "__main__":
    run()
