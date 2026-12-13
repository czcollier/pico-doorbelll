# Pico Doorbell — Workspace Context & Rules

This project (`pico-doorbell`) is a two-node **Raspberry Pi Pico W** MicroPython wireless doorbell chime for a **wired Google Nest Doorbell** (24V AC plug-in transformer, no existing house chime) that physically strikes an **antique brass door-mounted bell** via a solenoid.

For full hardware BOM, wiring details, and historical troubleshooting, see `PROJECT_NOTES.md`.

## Architecture & Hardware Summary

- **Single shared codebase (`main.py`) + `secrets.py`:** Toggled between nodes via `striker = True` (Striker) and `striker = False` (Sensor). Wi-Fi credentials live in gitignored `secrets.py` (see `secrets.py.example`)—both files must be uploaded to each Pico.
- **Network / Protocol:** Local Wi-Fi (Google Nest WiFi), UDP port `5005`, `b"RING:<id>"` / `b"ACK:<id>"` retry handshake (plus bare `b"RING"` for manual `nc` tests). Striker has a DHCP static IP reservation at `192.168.86.175` and binds `0.0.0.0:5005`. Keep `wlan.config(pm=0xa11140)` enabled after `wlan.active(True)` to avoid Wi-Fi sleep latency.
- **Sensor Node (`striker = False`):**
  - `SENSOR_PIN = 15` (`Pin.IN, Pin.PULL_UP`), active-LOW (`0` = ring detected).
  - Circuit: 24V AC Nest doorbell circuit (with Nest Chime Connector + 10W cement load resistor in parallel) → bridge rectifier → 24V optocoupler isolation board → Pico `GPIO 15`.
  - Full-wave rectified 60Hz AC dips to 0V every 8.3ms; any sensor reading/debounce logic must account for AC zero-crossings.
  - Powered via USB (not from the doorbell circuit).
- **Striker Node (`striker = True`):**
  - `SOLENOID_PIN = 16` (`Pin.OUT`) → Adafruit `#355` N-channel logic-level MOSFET (30V/60A) → push-pull linear solenoid with `1N4007` flyback diode across solenoid terminals.
  - Power: 3.7V LiPo + TP4056 USB-C charger + Adafruit PowerBoost 1000 (5V) + `1000µF 16V` low-ESR capacitor (`16YXJ1000MT810X16`).
  - Evaluating upgrade to a 10mm-stroke solenoid: either `TAU0730TM-14` (12V DC, 40Ω, 300mA, 3.6W — on hand; requires a dedicated 12V boost rail like `MT3608` or Pololu `U3V16F12`/`U3V40F12` sharing only common `GND` with the Pico) or drop-in 5V `Adafruit #3992` (6Ω, ~800mA at 5V).

## Coding & Hardware Safety Guidelines

- **MicroPython on Pico W:** Keep code compatible with MicroPython (`machine`, `network`, `socket`, `utime`/`time`) and suitable for cold-boot execution as `main.py` (uploaded via VS Code MicroPico extension).
- **Low latency (<500ms):** Avoid cloud/routine paths; keep local UDP triggering fast and reliable.
- **Hardware safety:**
  - Never route solenoid current through the Pico's micro-USB traces or apply >5.5V to `VSYS` / >3.3V to GPIO pins.
  - Never mix an external DC bench test source with the live 24V AC doorbell transformer.
  - Always preserve the `1N4007` flyback diode across the solenoid and bulk capacitance on the solenoid supply rail.
