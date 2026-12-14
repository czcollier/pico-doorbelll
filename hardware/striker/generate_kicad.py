#!/usr/bin/env python3
"""Generate KiCad 8 project, schematic, PCB, and PCBJam upload zip for Striker Node."""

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
    fp_cap_disc_508,
    fp_cap_radial_d63_p254,
    fp_cap_radial_d10_p500,
    fp_diode_do41,
    fp_diode_do201ad,
    fp_header_1x03,
    fp_led_5mm,
    fp_mounting_hole_m3,
    fp_pico_w_tht,
    fp_pololu_u3v16f12,
    fp_resistor_axial_1016,
    fp_terminal_508_2pin,
    fp_to220_vertical,
    pico_pad_nets,
    write_project_files,
)

PROJECT = "striker"
OUT_DIR = pathlib.Path(__file__).resolve().parent
BOARD_W = 85.0
BOARD_H = 62.0


def build_schematic() -> SchematicBuilder:
    sch = SchematicBuilder(PROJECT, "Pico Doorbell Striker Node (USB-C 5V/12V)", rev="1.0", paper="A4")

    sch.text("PICO DOORBELL STRIKER NODE (WALL-POWERED USB-C)", 25.4, 22.86, size=2.54)
    sch.text(
        "5V 2A+ USB-C input -> 1N5822 reverse-polarity -> 1N5819 OR-ing -> Pico VSYS.\\n"
        "J2 selects solenoid rail: Pin 1-2 = 12V (optional Pololu U3V16F12 for TAU0730TM-14)\\n"
        "or Pin 2-3 = 5V (for 5V solenoids; leave U2 socket empty).",
        25.4,
        30.48,
        size=1.27,
    )

    # Power input J1 (angle=180 puts Pin 2 top at y=60.96, Pin 1 bottom at y=63.50)
    sch.add_symbol("J1", "Connector_Generic:Conn_01x02", "5V_USB_IN", "TerminalBlock_5.08mm_1x02", 38.1, 63.5, angle=180, ref_offset=(-1.27, -6.35), val_offset=(-1.27, 5.08))
    sch.add_symbol("D2", "Device:D", "1N5822", "D_DO-201AD_P15.24mm", 55.88, 60.96, angle=180, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sch.add_symbol("D1", "Device:D", "1N5819", "D_DO-41_P10.16mm", 86.36, 60.96, angle=180, ref_offset=(0, -3.81), val_offset=(0, 3.81))

    # Power indicator R3 + D4
    sch.add_symbol("R3", "Device:R", "1k", "R_Axial_P10.16mm", 66.04, 73.66, angle=0, ref_offset=(-3.81, 0), val_offset=(3.81, 0))
    sch.add_symbol("D4", "Device:LED", "5V_PWR", "LED_D5.0mm_P2.54mm", 66.04, 86.36, angle=90, ref_offset=(5.08, -1.27), val_offset=(5.08, 1.27))

    # VSYS decoupling C2, C4
    sch.add_symbol("C2", "Device:C_Polarized", "100uF_16V", "CP_Radial_D6.3mm_P2.54mm", 101.6, 71.12, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("C4", "Device:C", "100nF", "C_Disc_P5.08mm", 119.38, 71.12, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))

    # Optional 12V Boost U2 (Pololu U3V16F12) + input caps C3, C5 + Selector J2
    sch.add_symbol("C3", "Device:C_Polarized", "100uF_16V", "CP_Radial_D6.3mm_P2.54mm", 45.72, 116.84, angle=0, ref_offset=(-6.35, -1.27), val_offset=(-6.35, 1.27))
    sch.add_symbol("C5", "Device:C", "100nF", "C_Disc_P5.08mm", 58.42, 116.84, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("U2", "Regulator_Switching:Pololu_U3V16F12", "U3V16F12", "Pololu_U3V16F12_THT", 78.74, 111.76, angle=0, ref_offset=(0, -7.62), val_offset=(0, -10.16))
    sch.add_symbol("J2", "Connector_Generic:Conn_01x03", "V_SOL_SEL", "PinHeader_1x03_P2.54mm", 104.14, 111.76, angle=0, ref_offset=(0, -6.35), val_offset=(0, 6.35))

    # Solenoid stage: C1 (1000uF), D3 (1N4007), J3 (SOLENOID), Q1 (IRLB8721), R1 (220), R2 (10k)
    sch.add_symbol("C1", "Device:C_Polarized", "1000uF_16V", "CP_Radial_D10.0mm_P5.00mm", 124.46, 127.0, angle=0, ref_offset=(6.35, -1.27), val_offset=(6.35, 1.27))
    sch.add_symbol("D3", "Device:D", "1N4007", "D_DO-41_P10.16mm", 147.32, 127.0, angle=270, ref_offset=(-5.08, -1.27), val_offset=(-5.08, 1.27))
    sch.add_symbol("J3", "Connector_Generic:Conn_01x02", "SOLENOID", "TerminalBlock_5.08mm_1x02", 162.56, 124.46, angle=0, ref_offset=(2.54, -5.08), val_offset=(2.54, 5.08))
    sch.add_symbol("Q1", "Device:Q_NMOS_GDS", "IRLB8721", "TO-220-3_Vertical", 144.78, 149.86, angle=0, ref_offset=(6.35, -1.905), val_offset=(6.35, 0.635))
    sch.add_symbol("R1", "Device:R", "220R", "R_Axial_P10.16mm", 121.92, 149.86, angle=90, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sch.add_symbol("R2", "Device:R", "10k", "R_Axial_P10.16mm", 111.76, 160.02, angle=0, ref_offset=(-5.08, -1.27), val_offset=(-5.08, 1.27))

    # Pico W U1
    sch.add_symbol("U1", "MCU_Module:RPi_Pico_W", "RPi_Pico_W", "RPi_Pico_W_THT", 213.36, 99.06, angle=0, ref_offset=(0, -29.21), val_offset=(0, 29.21))

    # --- Power Input Wiring ---
    j1_v5 = sch.pin_pos("J1", "2")
    j1_gnd = sch.pin_pos("J1", "1")
    d2_a = sch.pin_pos("D2", "2")
    d2_k = sch.pin_pos("D2", "1")
    d1_a = sch.pin_pos("D1", "2")
    d1_k = sch.pin_pos("D1", "1")

    sch.wire(j1_v5, d2_a)
    sch.label("V5_IN_RAW", (round((j1_v5[0] + d2_a[0]) / 2, 2), j1_v5[1]))
    gnd_j1 = (j1_gnd[0] + 5.08, j1_gnd[1] + 10.16)
    sch.wire_ortho(j1_gnd, gnd_j1, horiz_first=True)
    sch.add_gnd(*gnd_j1)
    sch.add_pwr_flag(*gnd_j1)

    # V5_BUS backbone (all branch points get explicit junctions + orthogonal stubs)
    sch.wire(d2_k, d1_a)
    v5_tap = (66.04, d2_k[1])
    sch.junction(v5_tap)
    sch.label("V5_BUS", (62.23, d2_k[1]))
    v5_flg_pt = (74.93, d2_k[1])
    sch.junction(v5_flg_pt)
    sch.wire(v5_flg_pt, (74.93, d2_k[1] - 5.08))
    sch.add_pwr_flag(74.93, d2_k[1] - 5.08)

    sch.wire(v5_tap, sch.pin_pos("R3", "1"))
    r3_2 = sch.pin_pos("R3", "2")
    d4_a = sch.pin_pos("D4", "2")
    sch.wire(r3_2, d4_a)
    sch.label("LED_5V_A", (r3_2[0], round((r3_2[1] + d4_a[1]) / 2, 2)))
    d4_k = sch.pin_pos("D4", "1")
    sch.wire(d4_k, (d4_k[0], d4_k[1] + 5.08))
    sch.add_gnd(d4_k[0], d4_k[1] + 5.08)

    # VSYS rail + caps (terminate wire cleanly at c4_1[0])
    c2_p = sch.pin_pos("C2", "1")
    c4_1 = sch.pin_pos("C4", "1")
    vsys_bus_y = d1_k[1]
    sch.wire(d1_k, (c4_1[0], vsys_bus_y))
    sch.junction((c2_p[0], vsys_bus_y))
    sch.wire((c2_p[0], vsys_bus_y), c2_p)
    sch.wire((c4_1[0], vsys_bus_y), c4_1)
    sch.label("VSYS", (c2_p[0] + 5.08, vsys_bus_y))

    c2_n = sch.pin_pos("C2", "2")
    c4_2 = sch.pin_pos("C4", "2")
    sch.wire(c2_n, (c2_n[0], c2_n[1] + 2.54))
    sch.add_gnd(c2_n[0], c2_n[1] + 2.54)
    sch.wire(c4_2, (c4_2[0], c4_2[1] + 2.54))
    sch.add_gnd(c4_2[0], c4_2[1] + 2.54)

    # --- Optional 12V Boost & Selector ---
    u2_vin = sch.pin_pos("U2", "3")
    u2_gnd = sch.pin_pos("U2", "2")
    u2_vout = sch.pin_pos("U2", "1")
    c3_p = sch.pin_pos("C3", "1")
    c5_1 = sch.pin_pos("C5", "1")

    sch.wire((40.64, u2_vin[1]), u2_vin)
    sch.label("V5_BUS", (40.64, u2_vin[1]))
    sch.junction((c3_p[0], u2_vin[1]))
    sch.junction((c5_1[0], u2_vin[1]))
    sch.wire((c3_p[0], u2_vin[1]), c3_p)
    sch.wire((c5_1[0], u2_vin[1]), c5_1)

    for p in (sch.pin_pos("C3", "2"), sch.pin_pos("C5", "2"), u2_gnd):
        sch.wire(p, (p[0], p[1] + 2.54))
        sch.add_gnd(p[0], p[1] + 2.54)

    j2_1 = sch.pin_pos("J2", "1")
    j2_2 = sch.pin_pos("J2", "2")
    j2_3 = sch.pin_pos("J2", "3")
    sch.wire(u2_vout, j2_1)
    sch.label("V12_BOOST", (round((u2_vout[0] + j2_1[0]) / 2, 2), u2_vout[1]))

    sch.wire((j2_3[0] - 5.08, j2_3[1]), j2_3)
    sch.label("V5_BUS", (j2_3[0] - 5.08, j2_3[1]))

    # J2 Pin 2 (V_SOL) -> C1+, D3.1(K), J3.2
    vsol_rail_y = j2_2[1]
    c1_p = sch.pin_pos("C1", "1")
    d3_k = sch.pin_pos("D3", "1")
    j3_vsol = sch.pin_pos("J3", "2")
    sch.wire(j2_2, (j3_vsol[0] - 7.62, vsol_rail_y))
    sch.junction((c1_p[0], vsol_rail_y))
    sch.junction((d3_k[0], vsol_rail_y))
    sch.wire((c1_p[0], vsol_rail_y), c1_p)
    sch.wire((d3_k[0], vsol_rail_y), d3_k)
    sch.wire_ortho((j3_vsol[0] - 7.62, vsol_rail_y), j3_vsol, horiz_first=False)
    sch.label("V_SOL", (114.3, vsol_rail_y))

    c1_n = sch.pin_pos("C1", "2")
    sch.wire(c1_n, (c1_n[0], c1_n[1] + 2.54))
    sch.add_gnd(c1_n[0], c1_n[1] + 2.54)

    # SOL_DRAIN: J3.1 <-> D3.2(A) <-> Q1.2(D)
    j3_drain = sch.pin_pos("J3", "1")
    d3_a = sch.pin_pos("D3", "2")
    q1_d = sch.pin_pos("Q1", "2")
    sch.wire_ortho(q1_d, d3_a, horiz_first=False)
    drain_tap = (d3_a[0], d3_a[1] + 5.08)
    sch.junction(drain_tap)
    sch.wire_ortho(drain_tap, j3_drain, horiz_first=True)
    sch.label("SOL_DRAIN", (147.32, drain_tap[1]))

    # MOSFET Gate & Source
    q1_s = sch.pin_pos("Q1", "3")
    sch.wire(q1_s, (q1_s[0], q1_s[1] + 2.54))
    sch.add_gnd(q1_s[0], q1_s[1] + 2.54)

    r1_1 = sch.pin_pos("R1", "1")
    r1_2 = sch.pin_pos("R1", "2")
    q1_g = sch.pin_pos("Q1", "1")
    r2_1 = sch.pin_pos("R2", "1")
    r2_2 = sch.pin_pos("R2", "2")

    sch.wire(r1_2, q1_g)
    sch.label("MOSFET_GATE", (round((r1_2[0] + q1_g[0]) / 2, 2), q1_g[1]))

    sch.wire((r2_1[0] - 5.08, r1_1[1]), r1_1)
    sch.junction((r2_1[0], r1_1[1]))
    sch.wire((r2_1[0], r1_1[1]), r2_1)
    sch.label("GP16", (r2_1[0] - 5.08, r1_1[1]))

    sch.wire(r2_2, (r2_2[0], r2_2[1] + 2.54))
    sch.add_gnd(r2_2[0], r2_2[1] + 2.54)

    # --- Pico W Connections ---
    p39 = sch.pin_pos("U1", "39")
    sch.wire(p39, (p39[0] + 10.16, p39[1]))
    sch.label("VSYS", (p39[0] + 10.16, p39[1]))

    p21 = sch.pin_pos("U1", "21")
    sch.wire(p21, (p21[0] + 10.16, p21[1]))
    sch.label("GP16", (p21[0] + 10.16, p21[1]))

    # All GND pins (3, 8, 13, 18 on left; 23, 28, 33, 38 on right)
    left_gnd_bus_x = sch.pin_pos("U1", "3")[0] - 5.08
    for pnum in ("3", "8", "13", "18"):
        pt = sch.pin_pos("U1", pnum)
        sch.wire(pt, (left_gnd_bus_x, pt[1]))
        if pnum in ("8", "13", "18"):
            sch.junction((left_gnd_bus_x, pt[1]))
    p3_gnd = sch.pin_pos("U1", "3")
    p18_gnd = sch.pin_pos("U1", "18")
    sch.wire((left_gnd_bus_x, p3_gnd[1]), (left_gnd_bus_x, p18_gnd[1] + 2.54))
    sch.add_gnd(left_gnd_bus_x, p18_gnd[1] + 2.54)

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

    used = {"3", "8", "13", "18", "21", "23", "28", "33", "38", "39"}
    for i in range(1, 41):
        pnum = str(i)
        if pnum not in used:
            sch.no_connect(sch.pin_pos("U1", pnum))

    return sch


def build_pcb(sch: SchematicBuilder) -> PCBBuilder:
    pcb = PCBBuilder(PROJECT, BOARD_W, BOARD_H, "Pico Doorbell Striker Node v1.0")

    def suuid(ref: str) -> str:
        return sch.sym_by_ref[ref].uuid

    # Mounting holes (4 corners, 3.2mm NPTH, 4.5mm inset)
    fp_mh = fp_mounting_hole_m3()
    for idx, (mx, my) in enumerate([(4.5, 4.5), (80.5, 4.5), (4.5, 57.5), (80.5, 57.5)], start=1):
        pcb.add_footprint(f"H{idx}", "MountingHole_3.2mm_M3", fp_mh, mx, my)

    # U1: Raspberry Pi Pico W socket
    pico_nets = pico_pad_nets("U1", {
        "3": "GND", "8": "GND", "13": "GND", "18": "GND",
        "21": "/GP16",
        "23": "GND", "28": "GND", "33": "GND", "38": "GND",
        "39": "/VSYS",
    })
    pcb.add_footprint(
        "U1", "RPi_Pico_W", fp_pico_w_tht(), 13.0, 4.5, 0.0,
        sch_uuid=suuid("U1"), pad_nets=pico_nets,
        ref_world_pos=(21.89, 26.5),
    )

    # J1: 5V USB-C Input Terminal (Right edge, Pin 2=top /V5_IN_RAW, Pin 1=bot GND)
    pcb.add_footprint(
        "J1", "5V_USB_IN", fp_terminal_508_2pin(), 77.5, 16.58, 90.0,
        sch_uuid=suuid("J1"), pad_nets={"1": "GND", "2": "/V5_IN_RAW"},
        ref_world_pos=(77.5, 20.6),
    )

    # D2: 1N5822 Schottky Reverse Polarity (Pin 1=K left, Pin 2=A right)
    pcb.add_footprint(
        "D2", "1N5822", fp_diode_do201ad(), 53.26, 11.5, 0.0,
        sch_uuid=suuid("D2"), pad_nets={"1": "/V5_BUS", "2": "/V5_IN_RAW"},
        ref_world_pos=(60.88, 7.6),
    )

    # D1: 1N5819 VSYS OR-ing Diode (Pin 1=K left, Pin 2=A right)
    pcb.add_footprint(
        "D1", "1N5819", fp_diode_do41(), 37.84, 7.0, 0.0,
        sch_uuid=suuid("D1"), pad_nets={"1": "/VSYS", "2": "/V5_BUS"},
        ref_world_pos=(42.92, 4.2),
    )

    # C2 & C4: VSYS Decoupling
    pcb.add_footprint(
        "C2", "100uF_16V", fp_cap_radial_d63_p254(), 37.5, 12.23, 270.0,
        sch_uuid=suuid("C2"), pad_nets={"1": "/VSYS", "2": "GND"},
        ref_world_pos=(37.5, 19.2),
    )
    pcb.add_footprint(
        "C4", "100nF", fp_cap_disc_508(), 43.5, 11.5, 270.0,
        sch_uuid=suuid("C4"), pad_nets={"1": "/VSYS", "2": "GND"},
        ref_world_pos=(43.5, 19.2),
    )

    # R3 & D4: 5V Power Indicator LED
    pcb.add_footprint(
        "R3", "1k", fp_resistor_axial_1016(), 50.5, 20.5, 0.0,
        sch_uuid=suuid("R3"), pad_nets={"1": "/V5_BUS", "2": "/LED_5V_A"},
        ref_world_pos=(55.58, 17.8),
    )
    pcb.add_footprint(
        "D4", "5V_PWR", fp_led_5mm(), 68.5, 20.5, 180.0,
        sch_uuid=suuid("D4"), pad_nets={"1": "GND", "2": "/LED_5V_A"},
        ref_world_pos=(67.23, 16.3),
    )

    # U2: Optional Pololu U3V16F12 12V Boost (1=VOUT, 2=GND, 3=VIN)
    pcb.add_footprint(
        "U2", "U3V16F12", fp_pololu_u3v16f12(), 42.0, 28.0, 0.0,
        sch_uuid=suuid("U2"), pad_nets={"1": "/V12_BOOST", "2": "GND", "3": "/V5_BUS"},
        ref_world_pos=(44.54, 36.2),
    )

    # C3 & C5: Boost Input Decoupling
    pcb.add_footprint(
        "C3", "100uF_16V", fp_cap_radial_d63_p254(), 53.5, 26.5, 270.0,
        sch_uuid=suuid("C3"), pad_nets={"1": "/V5_BUS", "2": "GND"},
        ref_world_pos=(53.5, 33.2),
    )
    pcb.add_footprint(
        "C5", "100nF", fp_cap_disc_508(), 59.5, 25.5, 270.0,
        sch_uuid=suuid("C5"), pad_nets={"1": "/V5_BUS", "2": "GND"},
        ref_world_pos=(59.5, 33.2),
    )

    # J2: Solenoid Voltage Selector Jumper (3=5V top, 2=V_SOL mid, 1=12V bot)
    pcb.add_footprint(
        "J2", "V_SOL_SEL", fp_header_1x03(), 65.0, 32.08, 90.0,
        sch_uuid=suuid("J2"), pad_nets={"1": "/V12_BOOST", "2": "/V_SOL", "3": "/V5_BUS"},
        ref_world_pos=(73.2, 29.54),
    )

    # C1: 1000uF Bulk Capacitor across /V_SOL / GND
    pcb.add_footprint(
        "C1", "1000uF_16V", fp_cap_radial_d10_p500(), 55.5, 46.0, 270.0,
        sch_uuid=suuid("C1"), pad_nets={"1": "/V_SOL", "2": "GND"},
        ref_world_pos=(55.5, 55.0),
    )

    # D3: 1N4007 Flyback Diode (1=K top /V_SOL, 2=A bot /SOL_DRAIN)
    pcb.add_footprint(
        "D3", "1N4007", fp_diode_do41(), 67.5, 39.5, 270.0,
        sch_uuid=suuid("D3"), pad_nets={"1": "/V_SOL", "2": "/SOL_DRAIN"},
        ref_world_pos=(64.0, 46.0),
    )

    # J3: Solenoid Terminal (Right edge, Pin 2=top /V_SOL, Pin 1=bot /SOL_DRAIN)
    pcb.add_footprint(
        "J3", "SOLENOID", fp_terminal_508_2pin(), 77.5, 44.58, 90.0,
        sch_uuid=suuid("J3"), pad_nets={"1": "/SOL_DRAIN", "2": "/V_SOL"},
        ref_world_pos=(70.8, 39.5),
    )

    # Q1: IRLB8721 N-Channel MOSFET (1=G, 2=D, 3=S)
    pcb.add_footprint(
        "Q1", "IRLB8721", fp_to220_vertical(), 66.0, 57.0, 0.0,
        sch_uuid=suuid("Q1"), pad_nets={"1": "/MOSFET_GATE", "2": "/SOL_DRAIN", "3": "GND"},
        ref_world_pos=(68.54, 52.6),
    )

    # R2 (10k pull-down) & R1 (220R gate resistor)
    pcb.add_footprint(
        "R2", "10k", fp_resistor_axial_1016(), 38.0, 58.16, 90.0,
        sch_uuid=suuid("R2"), pad_nets={"1": "/GP16", "2": "GND"},
        ref_world_pos=(41.8, 53.0),
    )
    pcb.add_footprint(
        "R1", "220R", fp_resistor_axial_1016(), 43.0, 58.0, 0.0,
        sch_uuid=suuid("R1"), pad_nets={"1": "/GP16", "2": "/MOSFET_GATE"},
        ref_world_pos=(48.08, 60.6),
    )

    # --- Routing (100% on F.Cu, keeping B.Cu GND plane completely uninterrupted!) ---
    pcb.add_track("/V5_IN_RAW", "F.Cu", [pcb.pad_pos("J1", "2"), pcb.pad_pos("D2", "2")], 1.2)

    d2_k = pcb.pad_pos("D2", "1")
    d1_a = pcb.pad_pos("D1", "2")
    r3_1 = pcb.pad_pos("R3", "1")
    u2_3 = pcb.pad_pos("U2", "3")
    c3_1 = pcb.pad_pos("C3", "1")
    c5_1 = pcb.pad_pos("C5", "1")
    j2_3 = pcb.pad_pos("J2", "3")

    pcb.add_track("/V5_BUS", "F.Cu", [d2_k, d1_a], 1.2)
    pcb.add_track("/V5_BUS", "F.Cu", [d2_k, (50.5, 14.5), r3_1], 1.2)
    pcb.add_track("/V5_BUS", "F.Cu", [r3_1, (47.08, 23.92), u2_3], 1.2)
    pcb.add_track("/V5_BUS", "F.Cu", [u2_3, (47.08, 25.0), (53.5, 25.0), c3_1], 1.2)
    pcb.add_track("/V5_BUS", "F.Cu", [(53.5, 25.0), (59.5, 25.0), c5_1], 1.2)
    pcb.add_track("/V5_BUS", "F.Cu", [(59.5, 25.0), (63.5, 25.0), (65.0, 26.5), j2_3], 1.0)

    pcb.add_track("/LED_5V_A", "F.Cu", [pcb.pad_pos("R3", "2"), pcb.pad_pos("D4", "2")], 0.4)

    d1_k = pcb.pad_pos("D1", "1")
    u1_39 = pcb.pad_pos("U1", "39")
    c2_1 = pcb.pad_pos("C2", "1")
    c4_1 = pcb.pad_pos("C4", "1")
    pcb.add_track("/VSYS", "F.Cu", [d1_k, u1_39], 0.8)
    pcb.add_track("/VSYS", "F.Cu", [d1_k, c2_1], 0.8)
    pcb.add_track("/VSYS", "F.Cu", [d1_k, (41.0, 9.5), c4_1], 0.8)

    u2_1 = pcb.pad_pos("U2", "1")
    j2_1 = pcb.pad_pos("J2", "1")
    pcb.add_track("/V12_BOOST", "F.Cu", [u2_1, (38.5, 28.0), (38.5, 41.2), (61.5, 41.2), (65.0, 37.7), j2_1], 1.0)

    j2_2 = pcb.pad_pos("J2", "2")
    d3_1 = pcb.pad_pos("D3", "1")
    j3_2 = pcb.pad_pos("J3", "2")
    c1_1 = pcb.pad_pos("C1", "1")
    pcb.add_track("/V_SOL", "F.Cu", [j2_2, (67.5, 29.54), d3_1], 1.0)
    pcb.add_track("/V_SOL", "F.Cu", [d3_1, j3_2], 1.2)
    pcb.add_track("/V_SOL", "F.Cu", [d3_1, (65.0, 42.0), (58.0, 46.0), c1_1], 1.2)

    pcb.add_track("/SOL_DRAIN", "F.Cu", [pcb.pad_pos("J3", "1"), (73.0, 49.66), pcb.pad_pos("D3", "2")], 1.2)
    pcb.add_track("/SOL_DRAIN", "F.Cu", [pcb.pad_pos("D3", "2"), (68.54, 51.0), pcb.pad_pos("Q1", "2")], 1.2)

    u1_21 = pcb.pad_pos("U1", "21")
    r2_1 = pcb.pad_pos("R2", "1")
    r1_1 = pcb.pad_pos("R1", "1")
    pcb.add_track("/GP16", "F.Cu", [u1_21, (34.5, 52.76), (34.5, 58.16), r2_1, r1_1], 0.4)
    pcb.add_track("/MOSFET_GATE", "F.Cu", [pcb.pad_pos("R1", "2"), pcb.pad_pos("Q1", "1")], 0.4)

    # --- Zones & RF Antenna Keepout ---
    pcb.add_copper_zone(
        CopperZone(
            net="GND",
            layer="B.Cu",
            name="GND_POUR",
            pts=[(0.5, 0.5), (84.5, 0.5), (84.5, 61.5), (0.5, 61.5)],
            thermal_gap=0.5,
            thermal_bridge=0.5,
            clearance=0.3,
        )
    )

    rf_poly = [
        (15.2, 46.0), (28.58, 46.0), (28.58, 54.5), (32.8, 54.5),
        (32.8, 62.0), (11.0, 62.0), (11.0, 54.5), (15.2, 54.5),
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
    pcb.add_dashed_box("F.SilkS", 11.2, 54.7, 32.6, 61.2, dash=1.2, gap=0.8, width=0.15)
    pcb.add_gr_text("ANTENNA KEEPOUT", "F.SilkS", 21.9, 57.9, size=0.95, thickness=0.15)
    pcb.add_gr_text("PICO DOORBELL STRIKER v1.0", "F.SilkS", 57.5, 2.5, size=1.1, thickness=0.18)

    pcb.add_gr_text("5V IN", "F.SilkS", 70.6, 14.8, angle=90.0, size=0.9, thickness=0.15)
    pcb.add_gr_text("+", "F.SilkS", 83.4, 11.5, size=1.0, thickness=0.15)
    pcb.add_gr_text("-", "F.SilkS", 83.4, 16.58, size=1.0, thickness=0.15)

    pcb.add_gr_text("SOL", "F.SilkS", 70.6, 42.5, angle=90.0, size=0.9, thickness=0.15)
    pcb.add_gr_text("+", "F.SilkS", 83.4, 39.5, size=1.0, thickness=0.15)
    pcb.add_gr_text("-", "F.SilkS", 83.4, 44.58, size=1.0, thickness=0.15)

    pcb.add_gr_text("5V", "F.SilkS", 68.4, 27.0, size=0.85, thickness=0.15)
    pcb.add_gr_text("SOL", "F.SilkS", 68.6, 29.54, size=0.85, thickness=0.15)
    pcb.add_gr_text("12V", "F.SilkS", 68.6, 32.08, size=0.85, thickness=0.15)
    pcb.add_gr_text("1-2:12V 2-3:5V", "F.SilkS", 67.5, 35.3, size=0.85, thickness=0.15)

    return pcb


def main() -> int:
    sch = build_schematic()
    pcb = build_pcb(sch)

    errors = pcb.verify(min_clearance=0.2, edge_clearance=0.5)
    if errors:
        print("STRIKER SELF-CHECK FAILED:", file=sys.stderr)
        for err in errors:
            print(" -", err, file=sys.stderr)
        return 1

    zip_path = write_project_files(OUT_DIR, PROJECT, sch, pcb)
    print(f"Striker self-check PASSED. Generated {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
