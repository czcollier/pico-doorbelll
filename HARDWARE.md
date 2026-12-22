# Pico Doorbell — Custom PCB Hardware Specification & Bring-Up Guide

This document locks down the electrical, mechanical, BOM, PCBJam/JLCPCB fabrication, assembly, and smoke-test specifications for both custom 2-layer through-hole PCBs in [`hardware/`](hardware/):

- **Striker Node PCB:** [`hardware/striker/`](hardware/striker/) (`85.0 × 62.0 mm`, `striker.zip`)
- **Sensor Node PCB:** [`hardware/sensor/`](hardware/sensor/) (`98.0 × 68.0 mm`, `sensor.zip`)

All KiCad 8 files are generated deterministically by [`hardware/striker/generate_kicad.py`](hardware/striker/generate_kicad.py) and [`hardware/sensor/generate_kicad.py`](hardware/sensor/generate_kicad.py) using the shared library [`hardware/kicad_lib.py`](hardware/kicad_lib.py).

---

## 1. Striker Node PCB (`hardware/striker/`)

### 1.1 Power Architecture & Protection (Wall-Powered USB-C)

> **Design simplification:** The earlier `3.7V LiPo + TP4056 + PowerBoost 1000` battery architecture was removed—if mains power is out, the Nest doorbell transformer and Wi-Fi router are also offline, so wall USB-C power is simpler, safer, and maintenance-free.

- **Primary Input (`J1`):** `5V DC` (`≥ 2A`) from a wall USB-C charger via an enclosure-mounted **5V USB-C power breakout** (with `5.1 kΩ` CC pull-down resistors) wired to `5.08 mm` screw terminal `J1` (`Pin 2 = +5V`, `Pin 1 = GND`).
- **Reverse-Polarity Protection (`D2`):** Series `1N5822` (`3A` Schottky, `DO-201AD`, `1.6 mm` drill) from `J1.2` (`/V5_IN_RAW`) to `/V5_BUS`.
- **Pico W `VSYS` OR-ing & Brownout Isolation (`D1`, `C2`, `C4`):**
  - `D1` (`1N5819`, `1A` Schottky) OR-feeds `/V5_BUS` into Pico W `VSYS` (Pin `39`) so plugging USB into the Pico during flashing never back-feeds `/V5_BUS` or the solenoid rail.
  - `C2` (`100 µF 16V` electrolytic) + `C4` (`100 nF 50V` ceramic) sit directly beside Pico `VSYS` (Pin `39`) / `GND` (Pin `38`) to prevent solenoid inrush dips from browning out the Pico.
- **5V Power LED (`R3`, `D4`):** `1 kΩ` + `5 mm` green LED across `/V5_BUS` → `GND`.
- **Optional 12V Boost Rail (`U2`, `C3`, `C5`):**
  - `U2` is a 3-pin `2.54 mm` female socket for a **Pololu `U3V16F12`** (`12V` fixed boost, `1.6 A` switch current, `13.1 × 8.1 mm` outline).
  - **Pin order (verify before inserting!):** **Pin 1 = `VOUT` (`/V12_BOOST`)**, **Pin 2 = `GND`**, **Pin 3 = `VIN` (`/V5_BUS`)**.
  - `C3` (`100 µF 16V`) + `C5` (`100 nF 50V`) decouple `U2` `VIN`/`GND` right next to the header.
- **Solenoid Voltage Selector (`J2`, 3-pin `2.54 mm` header):**
  - **Pin 1 = `12V` (`/V12_BOOST`)**, **Pin 2 = `SOL` (`/V_SOL`, center)**, **Pin 3 = `5V` (`/V5_BUS`)**.
  - Placing `/V_SOL` on the center pin makes shorting `12V` to `5V` physically impossible with a 2-pin jumper shunt.
  - **12V mode (`TAU0730TM-14`, 40 Ω / 300 mA):** Plug `Pololu U3V16F12` into `U2`, place jumper shunt on **Pins 1–2 (`12V`)**.
  - **5V mode (current mini 5V solenoid or `Adafruit #3992`):** Leave `U2` socket **empty**, place jumper shunt on **Pins 2–3 (`5V`)**.
- **Solenoid Switching Stage (`C1`, `D3`, `Q1`, `R1`, `R2`, `J3`):**
  - `C1`: `1000 µF 16V` (or `25V` in `10×16 mm` / `P5.00 mm`, e.g., Rubycon `16YXJ1000MT810X16`) bulk cap across `/V_SOL` and `GND`.
  - `R2` (`10 kΩ`) pull-down keeps `GP16` low during Pico reset/boot; `R1` (`220 Ω`) limits MOSFET gate charging current.
  - `Q1` (`IRLB8721PbF`, Adafruit `#355`, `TO-220-3`): **Pin 1 = `G` (`/MOSFET_GATE`)**, **Pin 2 = `D` (`/SOL_DRAIN`)**, **Pin 3 = `S` (`GND`)**.
  - `D3` (`1N4007` flyback diode): cathode stripe (`Pin 1`) to `/V_SOL`, anode (`Pin 2`) to `/SOL_DRAIN`.

### 1.2 Striker Pinout & Netlist Summary

| Net | Connected Pins | Trace Width | Notes |
| :--- | :--- | :--- | :--- |
| `GND` | `U1.3,8,13,18,23,28,33,38`, `J1.1`, `D4.1`, `U2.2`, `C2.2`, `C4.2`, `C3.2`, `C5.2`, `C1.2`, `R2.2`, `Q1.3` | `B.Cu` Zone | Unbroken `B.Cu` ground plane outside `ANTENNA KEEPOUT` |
| `/V5_IN_RAW` | `J1.2`, `D2.2 (A)` | `1.2 mm` | Raw 5V USB-C breakout input |
| `/V5_BUS` | `D2.1 (K)`, `D1.2 (A)`, `R3.1`, `U2.3 (VIN)`, `C3.1`, `C5.1`, `J2.3` | `1.0–1.2 mm` | Reverse-protected 5V main rail |
| `/VSYS` | `D1.1 (K)`, `U1.39 (VSYS)`, `C2.1`, `C4.1` | `0.8 mm` | ~4.7V isolated Pico supply (never >5.5V) |
| `/LED_5V_A` | `R3.2`, `D4.2 (A)` | `0.4 mm` | 5V power LED anode |
| `/V12_BOOST` | `U2.1 (VOUT)`, `J2.1` | `1.0 mm` | Optional 12V boost rail |
| `/V_SOL` | `J2.2`, `C1.1 (+)`, `D3.1 (K)`, `J3.2 (+)` | `1.0–1.2 mm` | Selected solenoid positive supply |
| `/SOL_DRAIN` | `J3.1 (-)`, `D3.2 (A)`, `Q1.2 (D)` | `1.2 mm` | Low-side switched solenoid return |
| `/GP16` | `U1.21 (GP16)`, `R2.1`, `R1.1` | `0.4 mm` | Active-HIGH solenoid trigger (`SOLENOID_PIN = 16`) |
| `/MOSFET_GATE` | `R1.2`, `Q1.1 (G)` | `0.4 mm` | MOSFET gate drive |

### 1.3 Striker Bill of Materials (BOM)

| Ref | Value / Part | Qty | Package / Footprint | Drill / Pitch | Notes |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `U1` | Raspberry Pi Pico W (in 2× 20-pin female headers) | 1 | `RPi_Pico_W_THT` | `1.0 mm` / `2.54 mm` | Solder female headers without Pico inserted |
| `U2` | Pololu `U3V16F12` 12V Boost (in 3-pin female header) | 0–1 | `Pololu_U3V16F12_THT` | `1.0 mm` / `2.54 mm` | Populate ONLY for 12V `TAU0730TM-14` solenoid |
| `J1`, `J3` | 2-pin `5.08 mm` screw terminal (`KF301` / `MKDS-1,5`) | 2 | `TerminalBlock_5.08mm_1x02` | `1.3 mm` / `5.08 mm` | Wire openings face right board edge |
| `J2` | 3-pin `2.54 mm` male pin header + 2-pin shunt | 1 | `PinHeader_1x03_P2.54mm` | `1.0 mm` / `2.54 mm` | `1-2: 12V`, `2-3: 5V` |
| `Q1` | `IRLB8721PbF` N-Channel MOSFET (Adafruit `#355`) | 1 | `TO-220-3_Vertical` | `1.1 mm` / `2.54 mm` | `1=G, 2=D, 3=S` |
| `D1` | `1N5819` Schottky diode (`40V 1A`) | 1 | `D_DO-41_P10.16mm` | `0.9 mm` / `10.16 mm` | `VSYS` OR-ing diode; band = `K` |
| `D2` | `1N5822` Schottky diode (`40V 3A`) | 1 | `D_DO-201AD_P15.24mm` | `1.6 mm` / `15.24 mm` | Reverse-polarity; band = `K` |
| `D3` | `1N4007` rectifier diode (`1000V 1A`) | 1 | `D_DO-41_P10.16mm` | `0.9 mm` / `10.16 mm` | Flyback clamp; band = `K` to `+` |
| `D4` | `5 mm` Green LED (`5V_PWR`) | 1 | `LED_D5.0mm_P2.54mm` | `0.9 mm` / `2.54 mm` | Flat / short lead (`Pin 1`) = `K` |
| `C1` | `1000 µF 16V` (or `25V`) low-ESR electrolytic (`16YXJ1000MT810X16`) | 1 | `CP_Radial_D10.0mm_P5.00mm` | `0.9 mm` / `5.00 mm` | `13 mm` courtyard supports `16V`/`25V` cans |
| `C2`, `C3` | `100 µF 16V` radial electrolytic | 2 | `CP_Radial_D6.3mm_P2.54mm` | `0.9 mm` / `2.54 mm` | Long lead (`+`) = `Pin 1` |
| `C4`, `C5` | `100 nF` (`0.1 µF`) `50V` ceramic cap | 2 | `C_Disc_P5.08mm` | `0.8 mm` / `5.08 mm` | Non-polarized |
| `R1` | `220 Ω` `1/4W` resistor | 1 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | Gate current limiter |
| `R2` | `10 kΩ` `1/4W` resistor | 1 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | Gate pull-down |
| `R3` | `1 kΩ` `1/4W` resistor | 1 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | Power LED current limit |

---

## 2. Doorbell Sensor Node PCB (`hardware/sensor/`)

### 2.1 Galvanic Isolation & 24V AC Detection Chain

- **Strict Two-Domain Layout:**
  - **HV Domain (`x ≤ 49.85 mm`):** `24V AC` doorbell circuit and rectified DC side. Zero `B.Cu` ground pour.
  - **Galvanic Isolation Barrier (`x = 50.3..55.3 mm`):** `5.0 mm` copper/track/via/pad keepout across the full `68.0 mm` height, yielding **`5.92 mm` pad-to-pad creepage** across `U2` (`PC817` `DIP-4_W7.62mm`).
  - **LV Domain (`x ≥ 55.77 mm`):** `3.3V` Pico W digital side with an isolated `B.Cu` `GND` pour.
- **Input, Chime Connector & Onboard 10W Load (`J1`, `J2`, `R5`):**
  - `J1` (`24VAC IN`): Connects the incoming `24V AC` doorbell circuit.
  - `J2` (`CHIME CONN`, wired in parallel with `J1` and `R5`): Connects the two white leads of the **Google Nest Chime Connector** puck.
  - `R5` (`30 Ω 10W` ceramic cement resistor, `47–48 × 10 mm` body on `53.34 mm` lead pitch): Mounted **on-board** in parallel across `/AC_1` and `/AC_2` (spaced `~10.9 mm` away from electrolytic capacitor `C1`, with no copper traces under its body; solder slightly elevated `~3–5 mm` above the FR-4 board for airflow) so the Google Nest Doorbell senses proper chime impedance and does not latch closed or overheat components.
- **Rectification & Smoothing (`BR1`, `C1`, `R4`):**
  - `BR1` (`W10M` / `W04M` round bridge rectifier, `1000V/400V 1.5A`): **Pin 1 (`+`) = `/RECT_POS`**, **Pin 2 (`~`) = `/AC_1`**, **Pin 3 (`-`) = `/RECT_NEG`**, **Pin 4 (`~`) = `/AC_2`**.
  - `C1` (`10 µF 50V` electrolytic) + `R4` (`22 kΩ 1/2W` bleed): bridges `8.3 ms` 60 Hz zero-crossings (`τ ≈ 24 ms` discharge) while dropping cleanly when the doorbell releases (`<50 ms`).
- **Current Limiting & Ring Indicator (`R1`, `R2`, `D1`, `U2`):**
  - `R1` + `R2` (`2× 1.2 kΩ 1/2W` in series = `2.4 kΩ`, `1W` combined rating) + `D1` (`RING` `5 mm` LED) feed `U2` (`PC817` in a 4-pin DIP socket):
    - At `24–28V AC` (`~32–38V` peak): `~8–10 mA` (`~0.11 W` per resistor — runs cool).
    - With a `9V DC` bench test battery: `~1.8 mA` (reliably illuminates `D1` and saturates `PC817`).
    - Raising forward threshold via `D1 + U2 LED` (`~3.2–4.6V` combined) resists false triggers from Nest standby trickle current.
- **LV Digital Output (`U2`, `R3`, `C3`, `C2`, `U1`):**
  - When `24V AC` rings, `PC817` pulls `/GP15_SENSOR` (Pico `GPIO 15`, Pin `20`) **LOW (`0`)** against `R3` (`10 kΩ` pull-up to `3V3`). `C3` (`100 nF`) filters fast contact/EMI transients.
  - Pico W is powered via its onboard **micro-USB port** (do not power from the doorbell transformer).

### 2.2 Sensor Pinout & Netlist Summary

| Net | Domain | Connected Pins | Notes |
| :--- | :--- | :--- | :--- |
| `/AC_1`, `/AC_2` | HV | `J1.1/2`, `J2.1/2`, `R5.1/2`, `BR1.2/4 (~)` | `1.5 mm` traces (`AC_1` on `F.Cu`, `AC_2` on `B.Cu`) |
| `/RECT_POS` | HV | `BR1.1 (+)`, `C1.1 (+)`, `R4.1`, `R1.1` | Full-wave rectified positive DC |
| `/RECT_NEG` | HV | `BR1.3 (-)`, `C1.2 (-)`, `R4.2`, `U2.2 (K)` | Isolated HV DC return (NOT connected to LV `GND`!) |
| `/HV_R_MID` | HV | `R1.2`, `R2.1` | Midpoint between `1.2 kΩ` limiter resistors |
| `/OPTO_LED_A` | HV | `R2.2`, `D1.2 (A)` | Series indicator LED anode |
| `/OPTO_ANODE` | HV | `D1.1 (K)`, `U2.1 (A)` | Optocoupler LED anode |
| `/GP15_SENSOR` | LV | `U2.4 (C)`, `R3.2`, `C3.1`, `U1.20 (GP15)` | Active-LOW ring detect (`SENSOR_PIN = 15`) |
| `/3V3` | LV | `U1.36 (3V3)`, `C2.1`, `R3.1` | Regulated 3.3V from Pico W (`3V3(OUT)`, not `3V3_EN`) |
| `GND` | LV | `U1.3,8,13,18,23,28,33,38`, `U2.3 (E)`, `C2.2`, `C3.2` | Isolated LV ground plane (`x ≥ 55.8 mm`) |

### 2.3 Sensor Bill of Materials (BOM)

| Ref | Value / Part | Qty | Package / Footprint | Drill / Pitch | Notes |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `U1` | Raspberry Pi Pico W (in 2× 20-pin female headers) | 1 | `RPi_Pico_W_THT` | `1.0 mm` / `2.54 mm` | USB-powered at top edge |
| `U2` | `PC817` optocoupler (in 4-pin `DIP-4` IC socket) | 1 | `DIP-4_W7.62mm_Socket` | `0.9 mm` / `7.62 mm` | Straddles 5mm barrier; Pin 1 U-notch up |
| `BR1` | `W10M` or `W04M` round bridge rectifier (`1.5A`) | 1 | `Diode_Bridge_W10M_Round` | `1.0 mm` / `5.08 mm` | Match flat edge & `+ ~ - ~` markings |
| `J1`, `J2` | 2-pin `5.08 mm` screw terminal (`KF301` / `MKDS-1,5`) | 2 | `TerminalBlock_5.08mm_1x02` | `1.3 mm` / `5.08 mm` | Wire openings face left board edge (`J1` = AC, `J2` = Nest Chime Connector) |
| `R5` | `30 Ω 10W` ceramic cement resistor (`47 × 10 mm` body) | 1 | `R_Cement_10W_P53.34mm` | `1.2 mm` / `53.34 mm` | Mount `~3–5 mm` elevated above PCB for airflow |
| `D1` | `5 mm` LED (`RING` indicator, Red or Green) | 1 | `LED_D5.0mm_P2.54mm` | `0.9 mm` / `2.54 mm` | Flat / short lead (`Pin 1`) = `K` |
| `C1` | `10 µF 50V` (or `63V`) radial electrolytic | 1 | `CP_Radial_D6.3mm_P2.54mm` | `0.9 mm` / `2.54 mm` | Rated ≥ 50V for 24V AC peak (~36V+) |
| `C2`, `C3` | `100 nF` (`0.1 µF`) `50V` ceramic cap | 2 | `C_Disc_P5.08mm` | `0.8 mm` / `5.08 mm` | Non-polarized |
| `R1`, `R2` | `1.2 kΩ` `1/2W` (`0.5W`) axial resistor | 2 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | Series pair (`2.4 kΩ`, `1W` total) |
| `R4` | `22 kΩ` `1/2W` (`0.5W`) axial resistor | 1 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | Bleed resistor across `C1` |
| `R3` | `10 kΩ` `1/4W` resistor | 1 | `R_Axial_P10.16mm` | `0.8 mm` / `10.16 mm` | `3.3V` pull-up on `GP15` |

---

## 3. Mechanical & RF Constraints (Both Boards)

- **Mounting:** Four `3.2 mm` NPTH M3 mounting holes (`4.5 mm` inset from corners) with `6.0 mm` standoff/screw-head clearance.
- **RF Antenna Keepout:** Both boards place the Pico W's CYW43 Wi-Fi antenna at the bottom board edge inside a copper-free `ANTENNA KEEPOUT` zone (`F.Cu` and `B.Cu` clear of pours, traces, vias, and screws).
- **Enclosures:** Use **ABS, polycarbonate, or 3D-printed PLA/PETG** enclosures—**never solid metal**, which blocks Wi-Fi. Ensure the Striker enclosure exposes the USB-C power breakout cleanly and leaves the bell-striking plunger aligned with a ~5–7 mm resting air gap for 10 mm-stroke solenoids.

---

## 4. PCBJam / `kicad-cli` → JLCPCB Fabrication Workflow

Pre-generated, flattened, zone-filled JLCPCB fabrication archives are already included in the repository:
- **Striker JLCPCB Zip:** [`hardware/striker/striker-jlcpcb.zip`](hardware/striker/striker-jlcpcb.zip)
- **Sensor JLCPCB Zip:** [`hardware/sensor/sensor-jlcpcb.zip`](hardware/sensor/sensor-jlcpcb.zip)

Both PCBJam upload archives ([`hardware/striker/striker.zip`](hardware/striker/striker.zip) and [`hardware/sensor/sensor.zip`](hardware/sensor/sensor.zip)) have also been verified locally with Python geometric checks, `kicad-cli sch erc` (0 violations), and `kicad-cli pcb drc --refill-zones --schematic-parity` (0 violations, 0 unconnected items, 0 parity errors).

### Option 1: Regenerate Locally via `kicad-cli`

```bash
for board in striker sensor; do
  rm -rf /tmp/jlcpcb_export/$board && mkdir -p /tmp/jlcpcb_export/$board
  kicad-cli pcb export gerbers \
    --layers F.Cu,B.Cu,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
    --no-protel-ext --check-zones \
    -o /tmp/jlcpcb_export/$board/ hardware/$board/$board.kicad_pcb
  kicad-cli pcb export drill \
    --format excellon --drill-origin absolute \
    --excellon-zeros-format decimal --excellon-units mm --excellon-separate-th \
    -o /tmp/jlcpcb_export/$board/ hardware/$board/$board.kicad_pcb
  rm -f /tmp/jlcpcb_export/$board/*-job.gbrjob hardware/$board/$board-jlcpcb.zip
  (cd /tmp/jlcpcb_export/$board && zip -q "$OLDPWD/hardware/$board/$board-jlcpcb.zip" *.gbr *.drl)
done
```

### Option 2: Export via PCBJam (`https://app.pcbjam.com/`)

For each board (`striker` and `sensor`):

1. Open **[https://app.pcbjam.com/](https://app.pcbjam.com/)** and upload `hardware/<board>/<board>.zip` (if updating an existing project, click **OK** on *"Update from zip"*).
2. Open `<board>.kicad_pcb`, press **`B`** to refill the `B.Cu` ground pour, and confirm visually that `ANTENNA KEEPOUT` (and the Sensor `5 mm` isolation corridor) remain completely copper-free.
3. Click **Inspect → Design Rules Checker → Run DRC** (verify **0 Errors** and **0 Unconnected Items**).
4. Export Gerbers via **File → Fabrication Outputs → Gerbers (.gbr)...**:
   - Select layers: `F.Cu`, `B.Cu`, `F.Silkscreen`, `B.Silkscreen`, `F.Mask`, `B.Mask`, `Edge.Cuts`.
   - Output directory: `gerbers/`.
   - **CRITICAL:** **UNCHECK `Use Protel filename extensions`** (PCBJam's zip export silently drops `.gtl`/`.gbl`/`.gm1` files, whereas `.gbr` files are preserved and accepted by JLCPCB).
   - Click **Plot**.
5. Click **Generate Drill Files...** in the same dialog:
   - Format: **Excellon**, Units: **Millimeters**, Zeros Format: **Decimal format**, Drill Origin: **Absolute**.
   - Click **Generate Drill File** (creates `*-PTH.drl` and `*-NPTH.drl`).
6. Download the project zip from PCBJam.

### Step B: Repackage for JLCPCB

Flatten `gerbers/` to the root of `<board>-jlcpcb.zip`:

```bash
# Example for striker (repeat with sensor):
rm -rf /tmp/jlcpcb_pkg && mkdir -p /tmp/jlcpcb_pkg
unzip -j ~/Downloads/<pcbjam-striker-export>.zip "gerbers/*" -d /tmp/jlcpcb_pkg
(cd /tmp/jlcpcb_pkg && zip -r "$PWD/hardware/striker/striker-jlcpcb.zip" .)
unzip -l hardware/striker/striker-jlcpcb.zip
```

Confirm all 9 files sit at the zip root (no `gerbers/` folder): `*-F_Cu.gbr`, `*-B_Cu.gbr`, `*-F_Mask.gbr`, `*-B_Mask.gbr`, `*-F_Silkscreen.gbr`, `*-B_Silkscreen.gbr`, `*-Edge_Cuts.gbr`, `*-PTH.drl`, `*-NPTH.drl`.

### Step C: JLCPCB Settings & Gerber Viewer Check

Upload `<board>-jlcpcb.zip` to **[https://cart.jlcpcb.com/quote](https://cart.jlcpcb.com/quote)** and inspect the **Gerber Viewer** before ordering:
- **Dimensions & Layers:** `85 × 62 mm` (Striker) / `98 × 68 mm` (Sensor), **2 Layers**.
- **Recommended Defaults:** `FR-4`, `PCB Qty: 5`, `1.6 mm` thickness, `Green` (fastest), `HASL(with lead)`, `1 oz` copper, `Tented` vias.

---

## 5. Assembly Order & Mandatory Pre-Power-On Smoke Tests

### Soldering Order (Shortest-to-Tallest)
Set iron temperature to **`650 °F` (`345 °C`)** for leaded `63/37` solder (`700 °F` / `370 °C` for lead-free). **Leave `U1` (Pico W), `U2` (`Pololu U3V16F12` / `PC817`), and the `J2` jumper unplugged until smoke testing completes:**

1. Axial resistors (`R1–R4`) — confirm values with a multimeter first.
2. Axial diodes (`D1–D3` on Striker) — align silver cathode band with the silkscreen stripe (`K`).
3. IC socket (`U2` `DIP-4` on Sensor) — align U-notch toward the top (`Pin 1`).
4. Bridge rectifier (`BR1` `W10M` on Sensor) — match flat side & `+ / ~ / - / ~` body symbols to silkscreen.
5. Ceramic caps (`100 nF`) and `5 mm` LEDs (flat edge / short lead = `Pin 1` `K`).
6. Female/male pin headers (`U1`, `U2`, `J2`) — tack two diagonal pins first to check squareness.
7. MOSFET (`Q1` `IRLB8721` on Striker) — metal tab faces top (`D3`/solenoid side), `G / D / S` leads match silkscreen.
8. Electrolytic caps (`10 µF`, `100 µF`, `1000 µF`) — long lead (`+`) into square `+` pad.
9. Screw terminals (`J1`, `J2`/`J3`) — wire openings facing outward toward board edge.
10. `10W` ceramic cement power resistor (`R5` on Sensor) — stand `~3–5 mm` proud of the PCB on its leads for airflow.

### Striker Smoke Test (Before Plugging in Pico W)

1. **Power OFF Continuity Check:** Measure across `J1` (`+5V` to `GND`) and `C2` (`VSYS` to `GND`)—confirm NO dead short (brief cap-charge chirp then rising Ω is normal).
2. **Verify `J2` Jumper Setting BEFORE Power-On:**
   - Using **5V solenoid:** confirm `U2` socket is **EMPTY** and shunt is on **Pins 2–3 (`5V`)**.
   - Using **12V `TAU0730TM-14`:** insert `Pololu U3V16F12` verifying **`VOUT`–`GND`–`VIN`** alignment, and put shunt on **Pins 1–2 (`12V`)**.
3. **Unloaded Voltage Check (No Pico W, No Solenoid):**
   - Connect `5V` USB-C supply to `J1`. Confirm `D4` (`5V_PWR`) LED lights.
   - Measure `/V5_BUS` (`C3 +` to `GND`): **`4.65–4.90 V`**.
   - Measure `VSYS` (`U1` Pin `39` to `Pin 38`): **`4.30–4.75 V`** (strictly `≤ 5.5 V`!).
   - If `U2` (`12V` boost) is installed, measure `J2` Pin `1` (`12V`) to `GND`: **`11.8–12.2 V`**.
4. **Power OFF**, seat Pico W (`U1`, USB port facing top edge), connect solenoid to `J3` (`+`/`-`), then power on and test via `echo -n "RING" | nc -u -w 1 192.168.86.175 5005`.

### Sensor Smoke Test (Before Connecting Live 24V AC)

1. **Isolation Resistance Check (Power OFF):** Measure resistance between ANY HV net (`J1`, `J2`, `R5`, `BR1`, `R1`, `U2` Pin `1`/`2`) and ANY LV net (`U1` `GND`, `3V3`, `GP15`, `U2` Pin `3`/`4`). Must read **open circuit (`OL` / `> 20 MΩ`)**.
2. **Low-Voltage Bench Test (`9V` DC Battery — AC Transformer Disconnected!):**
   - **Never connect a DC test battery while the live 24V AC transformer is attached.**
   - Insert `PC817` (`U2`) matching Pin 1 dot to socket U-notch, and seat Pico W (`U1`).
   - Power Pico W via its micro-USB port (`3.3V` between `U1` Pin `36` and `Pin 38`).
   - Measure `GP15` (`U1` Pin `20` to `GND`): **`~3.28–3.32 V`** (idle HIGH).
   - Touch a `9V` battery briefly across `J1` (`24VAC IN` — polarity doesn't matter because of `BR1`; note `R5` `30 Ω` draws ~`300 mA` at `9V`, so keep the tap brief): confirm `D1` (`RING`) LED lights and `GP15` drops to **`< 0.25 V`** (active LOW).
3. Disconnect the `9V` battery, wire the two white leads of the **Google Nest Chime Connector** into `J2` (`CHIME CONN`), wire incoming `24V AC` into `J1` (`24VAC IN`), and confirm a physical doorbell press triggers `D1` (`RING`) and fires the Striker.

---

## 6. 3D-Printed Enclosures (`hardware/*/enclosure/`)

Parametric, support-free FDM enclosures generated deterministically with Build123d (`OpenCASCADE`) directly from the PCB coordinates in Section 1–2:

- **Striker Enclosure (Floor-Sitting, Compact):** [`hardware/striker/enclosure/`](hardware/striker/enclosure/) — **`115.8 × 68.4 × 30.9 mm`** outer shell (`R = 2.5 mm` corner fillets, flat underside with 4× recessed `Ø8.5 × 0.5 mm` adhesive rubber-foot pockets under the corner columns, no external mounting tabs). Uses a flat, low-profile `4.4 mm` lid (`0.17%` overhang) with top-entry corner screws instead of long lid bosses.
- **Sensor Enclosure (Basement Wall-Mount):** [`hardware/sensor/enclosure/`](hardware/sensor/enclosure/) — **`160.8 × 75.8 × 40.4 mm`** body (**`186.8 mm`** ear-to-ear), featuring an internal **Google Nest Chime Connector** puck cradle, `24V AC` drop-in U-slot with lid closing tongue and dual zip-tie strain-relief posts, an internal **HV/LV galvanic isolation baffle** aligned with the `5.0 mm` PCB barrier (notched over `U2` `PC817`), and generous convection airflow (`30 mm` headroom above PCB + top grille + lower side intake slots) around `R5` (`30 Ω 10W`).

### 6.1 Generated Files & Print Orientations

*(Generated `.step`, `.stl`, and `.3mf` files are gitignored; regenerate them deterministically using Section 6.4.)*

| Node | Printable Files (`.step` / `.stl` / `.3mf`) | Print Orientation | Fit-Check & Assembly STEPs |
| :--- | :--- | :--- | :--- |
| **Striker** | `striker_base.*` | Upright on flat bottom (`Z = 0`) | `striker_enclosure_printable.step` (base + lid) |
| **Striker** | `striker_lid_print.*` | Flipped top-down (`Z = 0`, 4.4 mm tall, 0.17% overhangs) | `striker_enclosure_assembly.step` (w/ PCB + jacks) |
| **Sensor** | `sensor_base.*` | Upright on flat bottom (`Z = 0`) | `sensor_enclosure_printable.step` (base + lid) |
| **Sensor** | `sensor_lid_print.*` | Flipped top-down (`Z = 0`, <0.2% overhangs) | `sensor_enclosure_assembly.step` (w/ PCB + puck) |

### 6.2 Enclosure Hardware & Fastener BOM

| Node | Item | Qty | Spec / Notes |
| :--- | :--- | :---: | :--- |
| **Striker** | PCB mounting screws | 4 | **`M3 × 6 mm`** self-tapping into base standoffs (`Ø2.75 mm` pilot bores) |
| **Striker** | Lid screws | 4 | **`M3 × 12 mm`** SHCS/BHCS (top-entry through flat lid into corner base columns) |
| **Striker** | USB-C bulkhead jack | 1 | Round waterproof pigtail (`Ø11.8 mm` teardrop panel bore for `11–13.5 mm` spec, `~14 mm` nut/flange, debossed `5V`) |
| **Striker** | Solenoid barrel jack | 1 | **`DC-022B`** `5.5 × 2.1 mm` panel-mount jack (`Ø8.3 mm` teardrop bore, non-shorting, safe breakaway if cable snags, debossed `SOL`) |
| **Striker** | Rubber feet | 4 | `Ø8 mm` adhesive pads seated in underside recesses |
| **Sensor** | PCB mounting screws | 4 | **`M3 × 6 mm`** self-tapping into base standoffs (`Ø2.75 mm` pilot bores) |
| **Sensor** | Lid screws | 4 | **`M3 × 12 mm`** SHCS/BHCS (top-entry into independent corner columns) |
| **Sensor** | Wall-mount screws | 2 | **`#8`** wood/drywall screws (`Ø4.5 mm` mounting ear holes) |
| **Sensor** | Cable tie | 1–2 | Small nylon zip-tie on internal `-X` strain-relief posts for incoming `24V AC` cable |

> [!WARNING]
> **USB-C Panel-Mount Bulkhead Wiring (`CC1`/`CC2`):** Because the specified round USB-C pigtail breaks out raw **Green (`CC1`)** and **Yellow (`CC2`)** conductors with no onboard pull-downs, a **USB-C to USB-C (PD) charger will output `0 V`** unless you wire a **`5.1 kΩ` resistor from Green (`CC1`) to `GND` (Black)** and a second **`5.1 kΩ` resistor from Yellow (`CC2`) to `GND` (Black)**. (With a legacy **USB-A to USB-C** charger/cable, `5 V` is present immediately without the resistors.) Leave White (`D-`) and Blue (`D+`) unconnected and insulated. Always verify `Red = +5V` and `Black = GND` with a multimeter before connecting to `J1`.

### 6.3 Recommended FDM Print Settings

- **Material:** **PETG, ABS, or ASA strongly recommended for Sensor** (continuous heat from `R5` `30 Ω 10W` ceramic resistor); PLA or PETG is fine for Striker. Never use conductive/carbon-filled or metal enclosures (blocks Pico W Wi-Fi).
- **Nozzle / Layers / Infill:** `0.4 mm` nozzle, `0.20 mm` layer height, `3–4` perimeters (`1.2–1.6 mm` wall), `20%` gyroid infill, **no supports required**.
- **Assembly Notes:**
  - Start M3 self-tapping screws straight and turn gently to cut threads cleanly into the `Ø2.75 mm` bosses (avoid over-torquing).
  - Both enclosures expose the Pico W micro-USB port on the `+Y` wall so `main.py` / `secrets.py` can be updated without opening the case.
  - Viewing holes on the lids align directly with Striker `D4` (`5V_PWR`) and Sensor `D1` (`RING`).

### 6.4 Regenerating Enclosure CAD Files

```bash
PYTHONSAFEPATH=1 /home/czcollier/.gemini/antigravity/plugin_data/cad/venv/bin/python \
  hardware/striker/enclosure/generate_enclosure.py
PYTHONSAFEPATH=1 /home/czcollier/.gemini/antigravity/plugin_data/cad/venv/bin/python \
  hardware/sensor/enclosure/generate_enclosure.py
```

*(Note: `PYTHONSAFEPATH=1` prevents the repository's local `secrets.py` from shadowing Python's stdlib `secrets` module when importing `numpy`/`scipy`/`build123d`.)*
