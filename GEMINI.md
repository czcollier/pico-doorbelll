# Pico Doorbell — Workspace Context & Rules

This project (`pico-doorbell`) is a two-node **Raspberry Pi Pico W** MicroPython wireless doorbell chime for a **wired Google Nest Doorbell** (24V AC plug-in transformer, no existing house chime) that physically strikes an **antique brass door-mounted bell** via a solenoid.

For full hardware BOM, custom PCB specs, PCBJam/JLCPCB instructions, and bring-up checklists, see [HARDWARE.md](HARDWARE.md) and [PROJECT_NOTES.md](PROJECT_NOTES.md).

## Architecture & Hardware Summary

- **Single shared codebase (`main.py`) + `secrets.py`:** Toggled between nodes via `striker = True` (Striker) and `striker = False` (Sensor). Wi-Fi credentials live in gitignored `secrets.py` (see `secrets.py.example`)—both files must be uploaded to each Pico.
- **Network / Protocol:** Local Wi-Fi (Google Nest WiFi), UDP port `5005`, `b"RING:<id>"` / `b"ACK:<id>"` retry handshake (plus bare `b"RING"` for manual `nc` tests). Striker has a DHCP static IP reservation at `192.168.86.175` and binds `0.0.0.0:5005`. Keep `wlan.config(pm=0xa11140)` enabled after `wlan.active(True)` to avoid Wi-Fi sleep latency.
- **Sensor Node (`striker = False`, PCB in `hardware/sensor/`):**
  - `SENSOR_PIN = 15` (`Pin.IN, Pin.PULL_UP`), active-LOW (`0` = ring detected).
  - Circuit: 24V AC doorbell (`J1`) || Nest Chime Connector (`J2`) || onboard `30Ω 10W` cement load resistor (`R5`) → `W10M` bridge rectifier → `10µF` zero-crossing smoother + `2× 1.2kΩ 1/2W` series limiters + `RING` LED → `PC817` optocoupler across a `5.0mm` galvanic isolation barrier → Pico `GPIO 15`.
  - Full-wave rectified 60Hz AC dips to 0V every 8.3ms; software debounce (`RING_RESET_MS = 500`) + `10µF` HV filter ensure zero missed rings.
  - Powered via Pico W micro-USB port (isolated from the 24V AC doorbell circuit).
- **Striker Node (`striker = True`, PCB in `hardware/striker/`):**
  - `SOLENOID_PIN = 16` (`Pin.OUT`) → `220Ω` gate / `10kΩ` pull-down → Adafruit `#355` (`IRLB8721`) N-channel MOSFET → linear solenoid with `1N4007` flyback diode and `1000µF 16V` bulk capacitor (`16YXJ1000MT810X16`).
  - Power: Wall-powered via `5V 2A+` USB-C breakout into `J1` → `1N5822` reverse-polarity diode → `1N5819` OR-ing diode into Pico `VSYS`. Supports **both** `5V` solenoids (via jumper `J2` Pins `2-3`) and `12V` `TAU0730TM-14` (`40Ω`, `300mA`, via optional `Pololu U3V16F12` boost socket `U2` + jumper `J2` Pins `1-2`). (Earlier LiPo/TP4056/PowerBoost 1000 battery stage was removed.)

## Coding & Hardware Safety Guidelines

- **MicroPython on Pico W:** Keep code compatible with MicroPython (`machine`, `network`, `socket`, `utime`/`time`) and suitable for cold-boot execution as `main.py` (uploaded via VS Code MicroPico extension).
- **Low latency (<500ms):** Avoid cloud/routine paths; keep local UDP triggering fast and reliable.
- **Hardware safety:**
  - Never route solenoid current through the Pico's micro-USB traces or apply >5.5V to `VSYS` / >3.3V to GPIO pins.
  - Never mix an external DC bench test source with the live 24V AC doorbell transformer.
  - Always preserve the `1N4007` flyback diode across the solenoid and bulk capacitance on the solenoid supply rail.
