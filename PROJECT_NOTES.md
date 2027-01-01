# Pico Doorbell — Project Notes & History

> Distilled from the original 194-turn Gemini design & build chat ("Custom Doorbell Chime Project", May–Nov 2026) and follow-up PCB design work in [`HARDWARE.md`](HARDWARE.md) and [`hardware/`](hardware/).

## Project Goal
Build a low-latency (<500ms) local wireless chime for a **wired Google Nest Doorbell** (powered by a plug-in 24V AC transformer, with no existing house chime) that physically strikes an **antique 19th-century brass door-mounted twist bell** without modifying the antique gear mechanism.

---

## System Architecture (Two Raspberry Pi Pico W Nodes)

Both nodes share the modular MicroPython codebase (`main.py`, `striker_node.py`, `sensor_node.py`, `cloud_sync.py`, `ota_multi.py`, `boot.py`), configured per node via `settings.json` (`"role": "striker"` or `"sensor"`, see `settings.example.json`) and `wifi.json` (see `wifi.example.json`). Ring triggering remains 100% local LAN **UDP on port `5005`** (`< 500 ms` latency, works offline).

- **Protocol:** Sensor sends `b"RING:<id>"` and retries up to 6× (80ms timeout per attempt, ~480ms worst-case latency) until Striker replies with `b"ACK:<id>"`. Striker deduplicates repeated `<id>` retries and also accepts bare `b"RING"` (case-insensitive, whitespace-trimmed) for manual `nc` testing.
- **Striker Static IP:** `192.168.86.175` (default; also live-tunable from the admin console via `doorbellConfig` and auto-syncable from Striker's reported LAN IP; Striker binds `0.0.0.0:5005` non-blockingly with `SO_REUSEADDR`).
- **Wi-Fi Captive Portal & Status LED (`pico-wifi-ota`):** Uses `WifiManager` (multi-network up to 8 SSIDs, automatic `192.168.4.1` captive portal fallback on boot failure or remote admin command) and `StatusLED` (identical blink patterns to `pico-anemometer` and `spyder-fbv-bt`: 3× 400ms boot flash, solid OTA, 200ms portal/connecting, 300ms cloud error, 800ms offline, 60ms/5s healthy heartbeat). Calls `wlan.config(pm=0xa11140)` after Wi-Fi connect to prevent CYW43 sleep latency.
- **Multi-File Firestore OTA (`ota_multi.py` + `boot.py`):** Supports atomic multi-file `.py` bundles (`main.py`, `striker_node.py`, `sensor_node.py`, `cloud_sync.py`, `ota_multi.py`) with per-file SHA-256 + `compile()` verification and full `ota_manifest.json` rollback on boot failure.
- **Firebase Admin Console (`web/`):** Singleton Angular 20 + Tailwind CSS v4 + Firebase Hosting app restricted to allowlisted Google admins (`czcollier@gmail.com`, `collierdsc@gmail.com`) with live antique rotary chime tuning (`pulseOnMs`, `strikeDelayMs`, `strikeDecMs`, `minStrikeDelayMs`, optional spin-down coast), Quiet Hours (NTP-synced), Ring History, remote Test Ring / Reboot / Wi-Fi Portal commands, and multi-file OTA uploads.
- **Deploy workflow:** `just build` stages compiled `pico_wifi_ota/*.mpy` into `lib/` without clobbering multi-file `boot.py`; `just deploy` pushes all firmware files + `lib/` via `mpremote`; `just test` runs desktop unit tests.

---

## 1. Sensor Node (at 24V AC Nest Doorbell Transformer)

### Role
Detects when the wired Google Nest Doorbell triggers the chime circuit and immediately sends a UDP `b"RING"` packet to the Striker node.

### Hardware & Circuit
- **Controller:** Raspberry Pi Pico W (`striker = False`, `SENSOR_PIN = 15`, configured as `Pin.IN, Pin.PULL_UP`)
- **Power:** Powered separately via USB (not powered by the doorbell circuit or optocoupler).
- **Doorbell Power Supply:** Plug-in 24V AC transformer wired in series with the Google Nest Doorbell and the chime/sensor load.
- **Load / Nest Compatibility:**
  - Google Nest wired doorbells continuously draw a small standby current through the chime circuit and sense load impedance when ringing.
  - Without a sufficient parallel load (simulating a mechanical chime coil), the Nest either holds the circuit closed for ~30 seconds or heats up small resistors/LEDs.
  - **Setup:** Incoming `24V AC` (`J1`) + **Google Nest Chime Connector** (`J2`) + **onboard `30 Ω 10W` cement power resistor** (`R5`) all wired in parallel ahead of `BR1`, with Google Home chime setting set to **On / Mechanical** (or tested with Electronic).
- **AC-to-DC Isolation Chain (Custom PCB in [`hardware/sensor/`](hardware/sensor/)):**
  1. **Onboard Load & Bridge (`R5`, `BR1`):** Onboard `30 Ω 10W` cement resistor (`R5`) + packaged single-phase round through-hole bridge (`W10M` or `W04M`, 1.5A), replacing the earlier hand-soldered 4-diode bridge.
  2. **Smoothing & Current Limiting:** `10µF 50V` filter cap (`C1`) + `22kΩ 1/2W` bleed (`R4`) + `2× 1.2kΩ 1/2W` series resistors (`R1`, `R2`) + `RING` LED (`D1`).
  3. **Optocoupler (`U2`):** `PC817` in a `DIP-4` socket straddling a `5.0mm` copper-free galvanic isolation barrier (`5.92mm` pad-to-pad creepage), replacing the off-board `AOICRIE` module. Output side connects `3V3(OUT)` (`R3` `10kΩ` pull-up), `GND`, and `GPIO 15` (`SENSOR_PIN`, active-LOW). *(See [`HARDWARE.md`](HARDWARE.md) for BOM and smoke test.)*

### Sensor Notes & Known Quirks
- Because full-wave rectified 60Hz AC drops to 0V 120 times/sec (every 8.3ms), the optocoupler output pulses briefly HIGH at zero-crossings unless smoothed or debounced in software.
- Bench testing: Disconnect the live 24V AC transformer before applying a DC test source (e.g., 9V battery) to the bridge rectifier's `~` / `~` terminals. Never mix a DC test battery with the live AC transformer.

---

## 2. Striker Node (Mounted on the Door)

### Role
Listens on UDP port `5005` for `b"RING"` and pulses a linear push-pull solenoid against the inside rim of the antique brass bell.

### Hardware & Circuit
- **Controller:** Raspberry Pi Pico W (`striker = True`, `SOLENOID_PIN = 16`, `Pin.OUT`) on a screw-terminal breakout/expansion board.
- **Switching Stage:**
  - **MOSFET:** Adafruit `#355` N-channel logic-level MOSFET (IRLB8721 equivalent; 30V, 60A). Gate driven by `GPIO 16` (low-current signal), Drain to solenoid negative lead, Source to common `GND`.
  - **Flyback Diode:** `1N4007` (1000V, 1A) wired in reverse bias across the solenoid terminals (cathode/stripe to `+`, anode to MOSFET Drain side) to clamp inductive kickback.
- **Solenoid (Current):** 5V/3.7V mini push-pull linear solenoid (e.g., Adafruit Mini Push-Pull Solenoid / Uxcell JF-0730B). Mounted inside the bell at ~30° angle so the plunger strikes the inner edge without resting against the bell and muffling it.
  - Current strike pattern in `main.py`: `ring_chime(5)` — 5 pulses of 30ms ON / 30ms OFF, 0.5s pause, repeated twice.
- **Power System (Wall-Powered USB-C, Custom PCB in [`hardware/striker/`](hardware/striker/)):**
  - *Note:* The earlier `3.7V LiPo + TP4056 + PowerBoost 1000` battery subsystem was removed—if mains power fails, the Nest doorbell transformer and Wi-Fi router are also offline, so wall USB-C power simplifies the build and eliminates battery maintenance.
  - **Input & Protection:** `5V 2A+` USB-C wall charger via an enclosure-mounted USB-C breakout (`5.1kΩ` CC resistors) → `5.08mm` terminal (`J1`) → `1N5822` reverse-polarity Schottky (`D2`) → `1N5819` OR-ing diode (`D1`) into Pico `VSYS` (`C2` `100µF` + `C4` `100nF` decoupling).
  - **Dual 5V / 12V Solenoid Selection (`J2` + Optional `U2`):**
    - `5V` mode (`J2` Pins `2–3`, `U2` socket empty): drives 5V mini solenoids or `Adafruit #3992` (`6Ω`, ~800mA at 5V).
    - `12V` mode (`J2` Pins `1–2`, `Pololu U3V16F12` in `U2` socket): drives the on-hand `TAU0730TM-14` (`12V DC`, `40Ω`, `300mA`, `3.6W`, ~10mm stroke).
  - **Bulk Decoupling Capacitor (`C1`):** `1000µF` 16V low-ESR electrolytic (`16YXJ1000MT810X16`) across `/V_SOL` and `GND` near the solenoid and MOSFET.

### Mechanical & Timing Tips for 10mm-Stroke Solenoids
- Mount with a **~5–7mm gap** between the resting plunger tip and the bell so the plunger accelerates into its peak-force zone.
- Consider bumping `ring_chime()` pulse timing from `30ms` ON / `30ms` OFF to `45–60ms` ON / `60–80ms` OFF for heavier plungers (`TAU0730TM-14` or `Adafruit #3992`).
- See [`HARDWARE.md`](HARDWARE.md) for full Striker/Sensor BOMs, PCBJam/JLCPCB fabrication steps, and smoke-test procedures.

---

## Development & Troubleshooting Notes

- **IDE / Deployment:** VS Code with **MicroPico** extension. Upload **both** `main.py` and `secrets.py` to the Pico root filesystem so `main.py` runs automatically on cold boot.
- **UDP Testing from Linux:**
  ```bash
  echo -n "RING" | nc -u -w 1 192.168.86.175 5005
  ```
  *(Case-insensitive and whitespace-trimmed in `main.py`; replies with `ACK`.)*
- **Past Issues Solved / Identified:**
  1. **`OSError: [Errno 98] EADDRINUSE`:** Solved by setting `SO_REUSEADDR` and binding to `('0.0.0.0', PORT)` in `main.py`.
  2. **Google Nest WiFi UDP delivery:** Assigning a DHCP static IP reservation (`192.168.86.175`) resolved UDP routing issues.
  3. **Striker lockup after 1–2 strikes:** Caused by solenoid inrush current tripping PowerBoost 1000 / browning out the Pico (mitigated by bulk `1000µF` low-ESR capacitor, solid flyback diode placement, and clean high-current ground routing; do not power the solenoid through the Pico's micro-USB traces).
  4. **~10% missed presses (fixed in `main.py`):** Replaced single fire-and-forget UDP packet and 100ms polling with `RING:<id>` / `ACK:<id>` retries (6× @ 80ms), 5ms sensor polling with a 500ms HIGH reset window (bridging 8.3ms 60Hz AC zero-crossings), and periodic Wi-Fi reconnect checks. Requires flashing updated `main.py` + `secrets.py` to **both** Picos.
