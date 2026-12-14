#!/usr/bin/env python3
"""Generate KiCad 8 project, schematic, PCB, and PCBJam upload zip for Sensor Node."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kicad_lib import (  # noqa: E402
    CopperZone,
    KeepoutZone,
    PCBBuilder,
    SchematicBuilder,
    fp_bridge_w10m,
    fp_cap_disc_508,
    fp_cap_radial_d63_p254,
    fp_dip4_w762,
    fp_led_5mm,
    fp_mounting_hole_m3,
    fp_pico_w_tht,
    fp_resistor_axial_1016,
    fp_resistor_cement_10w,
    fp_terminal_508_2pin,
    pico_pad_nets,
    write_project_files,
)

PROJECT = "sensor"
OUT_DIR = pathlib.Path(__file__).resolve().parent
BOARD_W = 98.0
BOARD_H = 68.0


def build_schematic() -> SchematicBuilder:
    sch = SchematicBuilder(PROJECT, "Pico Doorbell Sensor Node (24V AC Isolated)", rev="1.1", paper="A4")

    sch.text("PICO DOORBELL SENSOR NODE (24V AC ISOLATED)", 25.4, 22.86, size=2.54)
    sch.text(
        "HV Side (Left): 24V AC doorbell (J1) || Nest Chime Connector (J2) || onboard 30R 10W cement load (R5)\\n"
        "-> W10M bridge -> 10uF filter + 2.4k (2x1.2k 1/2W) limiter + RING LED -> PC817 Pins 1-2.\\n"
        "LV Side (Right): 5.0mm galvanic isolation barrier -> Pico W GP15 (active-LOW, USB powered).",
        25.4,
        30.48,
        size=1.27,
    )

    # HV Terminals J1 (24V AC IN) & J2 (Nest Chime Connector parallel) + onboard 30R 10W load R5
    sch.add_symbol("J1", "Connector_Generic:Conn_01x02", "24V_AC_IN", "TerminalBlock_5.08mm_1x02", 40.64, 68.58, angle=180, ref_offset=(-1.27, -6.35), val_offset=(-1.27, 5.08))
    sch.add_symbol("J2", "Connector_Generic:Conn_01x02", "CHIME_CONN", "TerminalBlock_5.08mm_1x02", 40.64, 88.90, angle=180, ref_offset=(-1.27, -6.35), val_offset=(-1.27, 5.08))
    sch.add_symbol("R5", "Device:R", "30R_10W", "R_Cement_10W_P53.34mm", 60.96, 78.74, angle=0, ref_offset=(5.08, -1.27), val_offset=(5.08, 1.27))

    # Bridge Rectifier BR1 (W10M): 1=+ right, 2=~ bot, 3=- left, 4=~ top
    sch.add_symbol("BR1", "Diode_Bridge:W10M", "W10M", "Diode_Bridge_W10M_Round", 81.28, 78.74, angle=0, ref_offset=(3.81, -7.62), val_offset=(3.81, 7.62))

    # HV Filter C1 (10uF 50V) & Bleed R4 (22k 1/2W)
    sch.add_symbol("C1", "Device:C_Polarized", "10uF_50V", "CP_Radial_D6.3mm_P2.54mm", 99.06, 86.36, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("R4", "Device:R", "22k_0.5W", "R_Axial_P10.16mm", 114.30, 86.36, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))

    # Series Current Limiters R1, R2 (1.2k 1/2W each) + RING LED D1
    sch.add_symbol("R1", "Device:R", "1.2k_0.5W", "R_Axial_P10.16mm", 101.60, 66.04, angle=90, ref_offset=(0, -3.81), val_offset=(0, 5.08))
    sch.add_symbol("R2", "Device:R", "1.2k_0.5W", "R_Axial_P10.16mm", 116.84, 66.04, angle=90, ref_offset=(0, -3.81), val_offset=(0, 5.08))
    sch.add_symbol("D1", "Device:LED", "RING", "LED_D5.0mm_P2.54mm", 132.08, 66.04, angle=180, ref_offset=(0, -3.81), val_offset=(0, 5.08))

    # Optocoupler U2 (PC817) straddling isolation barrier
    sch.add_symbol("U2", "Isolator:PC817", "PC817", "DIP-4_W7.62mm_Socket", 152.40, 78.74, angle=0, ref_offset=(0, -6.35), val_offset=(0, 6.35))

    # LV Pull-up R3 (10k), Filter C3 (100nF), Decoupling C2 (100nF)
    sch.add_symbol("R3", "Device:R", "10k", "R_Axial_P10.16mm", 172.72, 63.50, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("C3", "Device:C", "100nF", "C_Disc_P5.08mm", 172.72, 86.36, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("C2", "Device:C", "100nF", "C_Disc_P5.08mm", 187.96, 86.36, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))

    # Pico W U1
    sch.add_symbol("U1", "MCU_Module:RPi_Pico_W", "RPi_Pico_W", "RPi_Pico_W_THT", 226.06, 93.98, angle=0, ref_offset=(0, -29.21), val_offset=(0, 29.21))

    # --- HV AC Input Wiring ---
    j1_1 = sch.pin_pos("J1", "1")
    j1_2 = sch.pin_pos("J1", "2")
    j2_1 = sch.pin_pos("J2", "1")
    j2_2 = sch.pin_pos("J2", "2")
    r5_1 = sch.pin_pos("R5", "1")
    r5_2 = sch.pin_pos("R5", "2")

    sch.wire(j1_1, (j1_1[0] + 5.08, j1_1[1]))
    sch.label("AC_1", (j1_1[0] + 5.08, j1_1[1]))
    sch.wire(j1_2, (j1_2[0] + 5.08, j1_2[1]))
    sch.label("AC_2", (j1_2[0] + 5.08, j1_2[1]))

    sch.wire(j2_1, (j2_1[0] + 5.08, j2_1[1]))
    sch.label("AC_1", (j2_1[0] + 5.08, j2_1[1]))
    sch.wire(j2_2, (j2_2[0] + 5.08, j2_2[1]))
    sch.label("AC_2", (j2_2[0] + 5.08, j2_2[1]))

    sch.wire(r5_1, (r5_1[0], r5_1[1] - 2.54))
    sch.label("AC_1", (r5_1[0], r5_1[1] - 2.54))
    sch.wire(r5_2, (r5_2[0], r5_2[1] + 2.54))
    sch.label("AC_2", (r5_2[0], r5_2[1] + 2.54))

    # Bridge AC inputs
    br_ac1 = sch.pin_pos("BR1", "2")
    br_ac2 = sch.pin_pos("BR1", "4")
    sch.wire(br_ac1, (br_ac1[0], br_ac1[1] + 5.08))
    sch.label("AC_1", (br_ac1[0], br_ac1[1] + 5.08))
    sch.wire(br_ac2, (br_ac2[0], br_ac2[1] - 5.08))
    sch.label("AC_2", (br_ac2[0], br_ac2[1] - 5.08))

    # RECT_POS rail: BR1.1(+) -> R1.1, C1+, R4.1
    br_pos = sch.pin_pos("BR1", "1")
    r1_1 = sch.pin_pos("R1", "1")
    r1_2 = sch.pin_pos("R1", "2")
    r2_1 = sch.pin_pos("R2", "1")
    r2_2 = sch.pin_pos("R2", "2")
    d1_a = sch.pin_pos("D1", "2")
    d1_k = sch.pin_pos("D1", "1")
    c1_p = sch.pin_pos("C1", "1")
    c1_n = sch.pin_pos("C1", "2")
    r4_1 = sch.pin_pos("R4", "1")
    r4_2 = sch.pin_pos("R4", "2")
    u2_a = sch.pin_pos("U2", "1")
    u2_k = sch.pin_pos("U2", "2")

    pos_bus_x = 91.44
    sch.wire(br_pos, (pos_bus_x, br_pos[1]))
    sch.junction((pos_bus_x, br_pos[1]))
    sch.wire((pos_bus_x, r1_1[1]), (pos_bus_x, c1_p[1] - 2.54))
    sch.wire((pos_bus_x, r1_1[1]), r1_1)
    sch.label("RECT_POS", (93.98, r1_1[1]))

    hv_bot_y = c1_p[1] - 2.54
    sch.wire((pos_bus_x, hv_bot_y), (r4_1[0], hv_bot_y))
    sch.junction((c1_p[0], hv_bot_y))
    sch.wire((c1_p[0], hv_bot_y), c1_p)
    sch.wire((r4_1[0], hv_bot_y), r4_1)

    # Series R1 -> R2 -> D1 -> U2.A
    sch.wire(r1_2, r2_1)
    sch.label("HV_R_MID", (round((r1_2[0] + r2_1[0]) / 2, 2), r1_2[1]))
    sch.wire(r2_2, d1_a)
    sch.label("OPTO_LED_A", (round((r2_2[0] + d1_a[0]) / 2, 2), d1_a[1]))
    sch.wire_ortho(d1_k, u2_a, horiz_first=True)
    sch.label("OPTO_ANODE", (d1_k[0] + 1.27, d1_k[1]))

    # RECT_NEG return: BR1.3(-), C1-, R4.2, U2.K
    br_neg = sch.pin_pos("BR1", "3")
    sch.wire(br_neg, (br_neg[0] - 2.54, br_neg[1]))
    sch.label("RECT_NEG", (br_neg[0] - 2.54, br_neg[1]))

    hv_neg_y = 96.52
    sch.wire(c1_n, (c1_n[0], hv_neg_y))
    sch.wire(r4_2, (r4_2[0], hv_neg_y))
    sch.wire((c1_n[0], hv_neg_y), (u2_k[0] - 5.08, hv_neg_y))
    sch.junction((r4_2[0], hv_neg_y))
    sch.wire_ortho((u2_k[0] - 5.08, hv_neg_y), u2_k, horiz_first=False)
    sch.label("RECT_NEG", (121.92, hv_neg_y))

    # --- LV 3.3V Side ---
    u2_c = sch.pin_pos("U2", "4")
    u2_e = sch.pin_pos("U2", "3")
    r3_1 = sch.pin_pos("R3", "1")
    r3_2 = sch.pin_pos("R3", "2")
    c3_1 = sch.pin_pos("C3", "1")
    c3_2 = sch.pin_pos("C3", "2")
    c2_1 = sch.pin_pos("C2", "1")
    c2_2 = sch.pin_pos("C2", "2")

    sch.wire(u2_c, (r3_2[0], u2_c[1]))
    sch.junction((r3_2[0], u2_c[1]))
    sch.wire(r3_2, (r3_2[0], c3_1[1]))
    sch.wire((r3_2[0], u2_c[1]), (r3_2[0] + 7.62, u2_c[1]))
    sch.label("GP15_SENSOR", (r3_2[0] + 7.62, u2_c[1]))

    sch.wire(r3_1, (r3_1[0], r3_1[1] - 2.54))
    sch.label("3V3", (r3_1[0], r3_1[1] - 2.54))
    sch.wire(c2_1, (c2_1[0], c2_1[1] - 2.54))
    sch.label("3V3", (c2_1[0], c2_1[1] - 2.54))

    sch.wire_ortho(u2_e, (u2_e[0] + 5.08, u2_e[1] + 5.08), horiz_first=True)
    sch.add_gnd(u2_e[0] + 5.08, u2_e[1] + 5.08)
    sch.add_pwr_flag(u2_e[0] + 5.08, u2_e[1] + 5.08)

    for p in (c3_2, c2_2):
        sch.wire(p, (p[0], p[1] + 2.54))
        sch.add_gnd(p[0], p[1] + 2.54)

    # --- Pico W Connections ---
    p20 = sch.pin_pos("U1", "20")
    sch.wire(p20, (p20[0] - 15.24, p20[1]))
    sch.label("GP15_SENSOR", (p20[0] - 15.24, p20[1]))

    p36 = sch.pin_pos("U1", "36")
    sch.wire(p36, (p36[0] + 10.16, p36[1]))
    sch.label("3V3", (p36[0] + 10.16, p36[1]))

    left_gnd_bus_x = sch.pin_pos("U1", "3")[0] - 5.08
    for pnum in ("3", "8", "13", "18"):
        pt = sch.pin_pos("U1", pnum)
        sch.wire(pt, (left_gnd_bus_x, pt[1]))
        if pnum in ("8", "13"):
            sch.junction((left_gnd_bus_x, pt[1]))
    p3_gnd = sch.pin_pos("U1", "3")
    p18_gnd = sch.pin_pos("U1", "18")
    sch.wire((left_gnd_bus_x, p3_gnd[1]), (left_gnd_bus_x, p18_gnd[1]))
    sch.junction((left_gnd_bus_x, p3_gnd[1]))
    sch.wire((left_gnd_bus_x, p3_gnd[1]), (left_gnd_bus_x, p3_gnd[1] - 5.08))
    sch.add_gnd(left_gnd_bus_x, p3_gnd[1] - 5.08, angle=180.0)

    right_gnd_bus_x = sch.pin_pos("U1", "38")[0] + 5.08
    for pnum in ("23", "28", "33", "38"):
        pt = sch.pin_pos("U1", pnum)
        sch.wire(pt, (right_gnd_bus_x, pt[1]))
        if pnum in ("23", "28", "33"):
            sch.junction((right_gnd_bus_x, pt[1]))
    p38_gnd = sch.pin_pos("U1", "38")
    p23_gnd = sch.pin_pos("U1", "23")
    sch.wire((right_gnd_bus_x, p38_gnd[1]), (right_gnd_bus_x, p23_gnd[1] + 2.54))
    sch.add_gnd(right_gnd_bus_x, p23_gnd[1] + 2.54)

    used = {"3", "8", "13", "18", "20", "23", "28", "33", "36", "38"}
    for i in range(1, 41):
        pnum = str(i)
        if pnum not in used:
            sch.no_connect(sch.pin_pos("U1", pnum))

    return sch


def build_pcb(sch: SchematicBuilder) -> PCBBuilder:
    pcb = PCBBuilder(PROJECT, BOARD_W, BOARD_H, "Pico Doorbell Sensor Node v1.1")

    def suuid(ref: str) -> str:
        return sch.sym_by_ref[ref].uuid

    # Mounting holes (4 corners, 3.2mm NPTH, 4.5mm inset)
    fp_mh = fp_mounting_hole_m3()
    for idx, (mx, my) in enumerate([(4.5, 4.5), (93.5, 4.5), (4.5, 63.5), (93.5, 63.5)], start=1):
        pcb.add_footprint(f"H{idx}", "MountingHole_3.2mm_M3", fp_mh, mx, my)

    # --- HV Side (x <= 49.85 mm) ---
    pcb.add_footprint(
        "J1", "24V_AC_IN", fp_terminal_508_2pin(), 7.5, 16.0, 270.0,
        sch_uuid=suuid("J1"), pad_nets={"1": "/AC_1", "2": "/AC_2"},
        ref_world_pos=(7.5, 11.4),
    )
    pcb.add_footprint(
        "J2", "CHIME_CONN", fp_terminal_508_2pin(), 7.5, 40.0, 270.0,
        sch_uuid=suuid("J2"), pad_nets={"1": "/AC_1", "2": "/AC_2"},
        ref_world_pos=(7.5, 35.4),
    )
    pcb.add_footprint(
        "R5", "30R_10W", fp_resistor_cement_10w(), 21.25, 7.33, 270.0,
        sch_uuid=suuid("R5"), pad_nets={"1": "/AC_1", "2": "/AC_2"},
        ref_world_pos=(21.25, 31.5),
    )
    pcb.add_footprint(
        "BR1", "W10M", fp_bridge_w10m(), 31.5, 27.0, 0.0,
        sch_uuid=suuid("BR1"), pad_nets={"1": "/RECT_POS", "2": "/AC_1", "3": "/RECT_NEG", "4": "/AC_2"},
        ref_world_pos=(34.04, 22.8),
    )
    pcb.add_footprint(
        "R1", "1.2k_0.5W", fp_resistor_axial_1016(), 31.5, 14.0, 0.0,
        sch_uuid=suuid("R1"), pad_nets={"1": "/RECT_POS", "2": "/HV_R_MID"},
        ref_world_pos=(36.58, 11.4),
    )
    pcb.add_footprint(
        "R2", "1.2k_0.5W", fp_resistor_axial_1016(), 45.5, 14.0, 270.0,
        sch_uuid=suuid("R2"), pad_nets={"1": "/HV_R_MID", "2": "/OPTO_LED_A"},
        ref_world_pos=(48.6, 19.08),
    )
    pcb.add_footprint(
        "D1", "RING", fp_led_5mm(), 44.5, 32.0, 180.0,
        sch_uuid=suuid("D1"), pad_nets={"1": "/OPTO_ANODE", "2": "/OPTO_LED_A"},
        ref_world_pos=(43.23, 27.6),
    )
    pcb.add_footprint(
        "R4", "22k_0.5W", fp_resistor_axial_1016(), 32.5, 41.0, 270.0,
        sch_uuid=suuid("R4"), pad_nets={"1": "/RECT_POS", "2": "/RECT_NEG"},
        ref_world_pos=(32.5, 54.4),
    )
    pcb.add_footprint(
        "C1", "10uF_50V", fp_cap_radial_d63_p254(), 40.5, 44.0, 270.0,
        sch_uuid=suuid("C1"), pad_nets={"1": "/RECT_POS", "2": "/RECT_NEG"},
        ref_world_pos=(40.5, 54.4),
    )

    # --- Optocoupler U2 straddling 5.0mm Isolation Barrier (x in [50.3, 55.3]) ---
    pcb.add_footprint(
        "U2", "PC817", fp_dip4_w762(), 49.0, 32.0, 0.0,
        sch_uuid=suuid("U2"), pad_nets={"1": "/OPTO_ANODE", "2": "/RECT_NEG", "3": "GND", "4": "/GP15_SENSOR"},
        ref_world_pos=(52.81, 28.2),
    )

    # --- LV 3.3V Side (x >= 55.77 mm) ---
    pico_nets = pico_pad_nets("U1", {
        "3": "GND", "8": "GND", "13": "GND", "18": "GND",
        "20": "/GP15_SENSOR",
        "23": "GND", "28": "GND", "33": "GND",
        "36": "/3V3",
        "38": "GND",
    })
    pcb.add_footprint(
        "U1", "RPi_Pico_W", fp_pico_w_tht(), 68.0, 6.0, 0.0,
        sch_uuid=suuid("U1"), pad_nets=pico_nets,
        ref_world_pos=(76.89, 28.0),
    )
    pcb.add_footprint(
        "R3", "10k", fp_resistor_axial_1016(), 61.5, 16.5, 270.0,
        sch_uuid=suuid("R3"), pad_nets={"1": "/3V3", "2": "/GP15_SENSOR"},
        ref_world_pos=(58.4, 21.58),
    )
    pcb.add_footprint(
        "C2", "100nF", fp_cap_disc_508(), 91.5, 16.16, 90.0,
        sch_uuid=suuid("C2"), pad_nets={"1": "/3V3", "2": "GND"},
        ref_world_pos=(94.8, 13.62),
    )
    pcb.add_footprint(
        "C3", "100nF", fp_cap_disc_508(), 61.5, 47.5, 270.0,
        sch_uuid=suuid("C3"), pad_nets={"1": "/GP15_SENSOR", "2": "GND"},
        ref_world_pos=(61.5, 44.4),
    )

    # --- Routing ---
    # HV AC_1 on F.Cu (1.5mm) - zero copper underneath R5 body!
    pcb.add_track("/AC_1", "F.Cu", [pcb.pad_pos("J1", "1"), (13.8, 16.0), (13.8, 40.0), pcb.pad_pos("J2", "1")], 1.5)
    pcb.add_track(
        "/AC_1", "F.Cu",
        [(13.8, 16.0), (13.8, 7.33), pcb.pad_pos("R5", "1"), (28.0, 7.33), (28.0, 32.08), pcb.pad_pos("BR1", "2")],
        1.5,
    )

    # HV AC_2 on B.Cu (1.5mm) - zero GND pour on HV side, zero copper under R5 body!
    pcb.add_track("/AC_2", "B.Cu", [pcb.pad_pos("J1", "2"), (13.8, 21.08), (13.8, 45.08), pcb.pad_pos("J2", "2")], 1.5)
    pcb.add_track(
        "/AC_2", "B.Cu",
        [(13.8, 45.08), (13.8, 60.67), pcb.pad_pos("R5", "2"), (29.0, 60.67), (29.0, 21.5), (36.58, 21.5), pcb.pad_pos("BR1", "4")],
        1.5,
    )

    # HV RECT_POS on F.Cu (0.8mm)
    br1_1 = pcb.pad_pos("BR1", "1")
    pcb.add_track("/RECT_POS", "F.Cu", [br1_1, pcb.pad_pos("R1", "1")], 0.8)
    pcb.add_track("/RECT_POS", "F.Cu", [br1_1, (34.04, 29.54), (34.04, 38.0), pcb.pad_pos("R4", "1")], 0.8)
    pcb.add_track("/RECT_POS", "F.Cu", [(34.04, 38.0), (40.5, 38.0), pcb.pad_pos("C1", "1")], 0.8)

    # HV RECT_NEG on F.Cu (0.8mm / 0.6mm)
    br1_3 = pcb.pad_pos("BR1", "3")
    pcb.add_track(
        "/RECT_NEG", "F.Cu",
        [br1_3, (39.0, 32.08), (39.0, 36.2), (45.5, 36.2), (49.0, 36.2), pcb.pad_pos("U2", "2")],
        0.6,
    )
    pcb.add_track(
        "/RECT_NEG", "F.Cu",
        [(45.5, 36.2), (45.5, 46.54), pcb.pad_pos("C1", "2")],
        0.8,
    )
    pcb.add_track(
        "/RECT_NEG", "F.Cu",
        [(45.5, 46.54), (45.5, 51.16), pcb.pad_pos("R4", "2")],
        0.8,
    )

    # HV_R_MID, OPTO_LED_A, OPTO_ANODE
    pcb.add_track("/HV_R_MID", "F.Cu", [pcb.pad_pos("R1", "2"), pcb.pad_pos("R2", "1")], 0.6)
    pcb.add_track("/OPTO_LED_A", "F.Cu", [pcb.pad_pos("R2", "2"), (41.96, 24.16), pcb.pad_pos("D1", "2")], 0.6)
    pcb.add_track("/OPTO_ANODE", "F.Cu", [pcb.pad_pos("D1", "1"), pcb.pad_pos("U2", "1")], 0.6)

    # LV Routing (100% on F.Cu, keeping B.Cu GND plane uninterrupted!)
    pcb.add_track(
        "/3V3", "F.Cu",
        [pcb.pad_pos("U1", "36"), pcb.pad_pos("C2", "1"), (89.0, 16.16), (89.0, 2.2), (61.5, 2.2), pcb.pad_pos("R3", "1")],
        0.5,
    )
    pcb.add_track(
        "/GP15_SENSOR", "F.Cu",
        [pcb.pad_pos("U2", "4"), (61.5, 32.0), pcb.pad_pos("R3", "2")],
        0.4,
    )
    pcb.add_track(
        "/GP15_SENSOR", "F.Cu",
        [(61.5, 32.0), (61.5, 47.5), (64.5, 47.5), (64.5, 54.26), pcb.pad_pos("U1", "20")],
        0.4,
    )

    # --- LV-Only B.Cu GND Pour & Keepouts ---
    pcb.add_copper_zone(
        CopperZone(
            net="GND",
            layer="B.Cu",
            name="LV_GND_POUR",
            pts=[(55.8, 0.5), (97.5, 0.5), (97.5, 67.5), (55.8, 67.5)],
            thermal_gap=0.5,
            thermal_bridge=0.5,
            clearance=0.3,
        )
    )

    # Isolation Keepout (5.0mm corridor x in [50.3, 55.3], full height)
    pcb.add_keepout(
        KeepoutZone(
            name="HV_LV_ISOLATION_BARRIER",
            layers=["F.Cu", "B.Cu"],
            pts=[(50.3, 0.0), (55.3, 0.0), (55.3, 68.0), (50.3, 68.0)],
            tracks="not_allowed",
            vias="not_allowed",
            pads="not_allowed",
            copperpour="not_allowed",
            footprints="allowed",
        )
    )

    # Pico W RF Antenna Keepout
    rf_poly = [
        (70.2, 47.5), (83.58, 47.5), (83.58, 56.0), (87.8, 56.0),
        (87.8, 68.0), (66.0, 68.0), (66.0, 56.0), (70.2, 56.0),
    ]
    pcb.add_keepout(
        KeepoutZone(
            name="RF_ANTENNA_KEEPOUT",
            layers=["F.Cu", "B.Cu"],
            pts=rf_poly,
            tracks="not_allowed",
            vias="not_allowed",
            pads="not_allowed",
            copperpour="not_allowed",
            footprints="allowed",
        )
    )

    # --- Silkscreen Documentation ---
    pcb.add_dashed_box("F.SilkS", 66.2, 56.2, 87.6, 66.8, dash=1.2, gap=0.8, width=0.15)
    pcb.add_gr_text("ANTENNA KEEPOUT", "F.SilkS", 76.9, 61.5, size=0.95, thickness=0.15)

    # Isolation line broken around U2 socket (y in [29.5, 36.5])
    pcb.add_dashed_line("F.SilkS", (52.8, 1.5), (52.8, 26.5), dash=1.4, gap=0.9, width=0.18)
    pcb.add_dashed_line("F.SilkS", (52.8, 37.5), (52.8, 66.5), dash=1.4, gap=0.9, width=0.18)
    pcb.add_gr_text("ISOLATION 5mm", "F.SilkS", 54.8, 50.0, angle=90.0, size=0.9, thickness=0.15)

    pcb.add_gr_text("PICO DOORBELL SENSOR v1.1", "F.SilkS", 36.0, 2.5, size=1.1, thickness=0.18)
    pcb.add_gr_text("24VAC IN", "F.SilkS", 7.5, 25.8, size=0.85, thickness=0.15)
    pcb.add_gr_text("CHIME CONN", "F.SilkS", 7.5, 49.8, size=0.85, thickness=0.15)
    pcb.add_gr_text("30R 10W", "F.SilkS", 21.25, 36.5, angle=90.0, size=0.95, thickness=0.15)
    pcb.add_gr_text("RING", "F.SilkS", 43.23, 37.5, size=0.85, thickness=0.15)

    return pcb


def main() -> int:
    sch = build_schematic()
    pcb = build_pcb(sch)

    errors = pcb.verify(min_clearance=0.2, edge_clearance=0.5, isolation_x_range=(50.3, 55.3))
    if errors:
        print("SENSOR SELF-CHECK FAILED:", file=sys.stderr)
        for err in errors:
            print(" -", err, file=sys.stderr)
        return 1

    extra_classes = [
        {
            "bus_width": 12,
            "clearance": 0.6,
            "diff_pair_gap": 0.25,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2,
            "line_style": 0,
            "microvia_diameter": 0.5,
            "microvia_drill": 0.1,
            "name": "HV_24VAC",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 1,
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 1.2,
            "via_diameter": 0.9,
            "via_drill": 0.5,
            "wire_width": 6,
        }
    ]
    zip_path = write_project_files(OUT_DIR, PROJECT, sch, pcb, extra_netclasses=extra_classes)
    print(f"Sensor self-check PASSED. Generated {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
