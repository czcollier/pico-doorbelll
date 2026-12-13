# Pico Doorbell — Project Notes & History

> Distilled from the original 194-turn Gemini design & build chat ("Custom Doorbell Chime Project", May–Nov 2026) and follow-up work in this workspace.

## Project Goal
Build a low-latency (<500ms) local wireless chime for a **wired Google Nest Doorbell** (powered by a plug-in 24V AC transformer, with no existing house chime) that physically strikes an **antique 19th-century brass door-mounted twist bell** without modifying the antique gear mechanism.

---

## System Architecture (Two Raspberry Pi Pico W Nodes)

Both nodes run the same MicroPython codebase (`main.py`), toggled via `striker = True` (Striker) or `striker = False` (Sensor). They communicate over local Wi-Fi (Google Nest WiFi) using **UDP on port `5005`**.

- **Protocol:** Sensor sends `b"RING:<id>"` and retries up to 6× (80ms timeout per attempt, ~480ms worst-case latency) until Striker replies with `b"ACK:<id>"`. Striker deduplicates repeated `<id>` retries and also accepts bare `b"RING"` (case-insensitive, whitespace-trimmed) for manual `nc` testing.
- **Striker Static IP:** `192.168.86.175` (configured via DHCP static lease on Google Nest WiFi; Striker binds to `0.0.0.0:5005` with `SO_REUSEADDR`)
- **Wi-Fi Power Management:** `wlan.config(pm=0xa11140)` (called *after* `wlan.active(True)` to disable CYW43 power-saving and avoid sleeping through UDP packets); both nodes check `wlan.isconnected()` every 10s and reconnect automatically.
- **Credentials:** Stored in gitignored `secrets.py` (see `secrets.py.example`); upload `secrets.py` alongside `main.py` to both Picos.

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
  - **Setup:** Nest Chime Connector + **10W cement power resistor** wired in parallel with the sensor input, with Google Home chime setting set to **On / Mechanical** (or tested with Electronic).
- **AC-to-DC Isolation Chain:**
  1. **Bridge Rectifier:** Converts 24V AC to pulsed DC. Originally hand-soldered from 4 discrete diodes (later suspected failed); recommended replacement is a single packaged rectifier (`W10M`, `W04M`, or `DF10S`).
  2. **Optocoupler Isolation Board:** `AOICRIE 1-Channel 24V Optocoupler Isolation Board` (or standard `4N35` / `PC817` with current-limiting resistor).
     - Input side: Rectified DC from bridge rectifier.
     - Output side: `VCC` to Pico `3V3(OUT)` (not `3V3_EN`), `GND` to Pico `GND`, output signal to `GPIO 15` (`SENSOR_PIN`). Pulls `GPIO 15` **LOW (`0`)** when the doorbell rings.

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
- **Power System (Battery):**
  - `3.7V` LiPo battery
  - `TP4056` USB-C 5V 1A LiPo charging module
  - **Adafruit PowerBoost 1000 (`#2030`)** stepping up to 5V (`VSYS` on Pico + solenoid supply)
  - **Bulk Decoupling Capacitor:** `1000µF` 16V low-ESR electrolytic (`16YXJ1000MT810X16`) across the 5V/GND rail near the solenoid to absorb inrush spikes.

### Potential Solenoid Upgrades (Longer Reach & Stronger Strike)
1. **`TAU0730TM-14` Solenoid (12V, 40Ω — already on hand):**
   - **Specs:** 12V DC, 40Ω → `0.30A` (300mA), `3.6W`. Larger `0730` frame (~10mm stroke) with a brass plunger tip on the non-spring end.
   - **Compatibility:** Existing MOSFET (`#355`), `1N4007` diode, and `1000µF / 16V` capacitor all handle 12V / 300mA safely.
   - **Power requirement:** Needs a dedicated 12V rail fed from the LiPo (TP4056 `OUT+`/`OUT-`) so solenoid surges stay completely off the PowerBoost 1000:
     - **Amazon adjustable option:** `MT3608` DC-DC step-up boost converter (`2V–24V` in). Dial to `12.0V` with a multimeter (e.g., Klein MM325 on 20V DC range) *before* connecting the 16V capacitor or solenoid, and lock the trimpot screw with nail polish/hot glue against door vibration. (Avoid `XL6009`—min input ~5V.)
     - **Fixed 12V option (Pololu/DigiKey):** Pololu `U3V16F12` (1.6A cont / 2A peak in) or `U3V40F12` (3.5A cont / 9.5A peak in).
   - **Safety:** **Never connect 12V to Pico `VSYS` (max 5.5V)**—only share common `GND`.
2. **5V Drop-In Alternative: `Adafruit #3992` (Medium Push-Pull Solenoid — 5V/6V):**
   - **Specs:** `27mm` body, `55.4mm` total shaft, `10mm` stroke, `6Ω` (~800mA at 5V). Runs directly off the existing PowerBoost 1000 with zero power-supply changes.
3. **Mechanical & Timing Tips for 10mm-Stroke Solenoids:**
   - Mount with a **~5–7mm gap** between the resting plunger tip and the bell so the plunger accelerates into its peak-force zone.
   - Consider bumping `ring_chime()` pulse timing from `30ms` ON / `30ms` OFF to `45–60ms` ON / `60–80ms` OFF for heavier plungers.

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
