#!/usr/bin/env python3
"""Generate parametric 3D-printable enclosure CAD files for the Striker Node.

Uses Build123d (OpenCASCADE) to produce support-free FDM parts sized tightly
around the 85.0 x 62.0 x 1.6 mm Striker PCB (`hardware/striker/generate_kicad.py`).

Coordinate convention (matching KiCad F.Cu top view without mirroring):
  bx = kx
  by = BOARD_H - ky
  z  = 0.0 at bottom exterior of enclosure base

Outputs written to this directory:
  - striker_base.step / .stl / .3mf
  - striker_lid_print.step / .stl / .3mf  (flipped upside-down, top face on Z=0)
  - striker_enclosure_printable.step      (assembled base + lid)
  - striker_enclosure_assembly.step       (full colored fit-check w/ PCB + jacks)

Run with GemCAD's Build123d venv:
  /home/czcollier/.gemini/antigravity/plugin_data/cad/venv/bin/python \
      hardware/striker/enclosure/generate_enclosure.py
"""

from __future__ import annotations

import pathlib
from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Color,
    Compound,
    Cone,
    Cylinder,
    Location,
    Locations,
    Mode,
    Plane,
    Polygon,
    RectangleRounded,
    Rot,
    SlotOverall,
    Text,
    chamfer,
    export_step,
    export_stl,
    extrude,
    fillet,
)

# ---------------------------------------------------------------------------
# Parametric Dimensions (mm)
# ---------------------------------------------------------------------------
OUT_DIR = pathlib.Path(__file__).resolve().parent

# PCB bounds (origin at PCB bottom-left: bx in [0, 85], by in [0, 62])
BOARD_W = 85.0
BOARD_H = 62.0
BOARD_T = 1.6

# Enclosure clearances & walls
CLEAR_LEFT = 7.4           # Room for left corner lid screw columns outside PCB
CLEAR_Y = 1.2
JACK_BAY_X = 19.0          # Space past PCB right edge for jacks + wire bends
WALL_T = 2.0               # -X, -Y, +Y walls
JACK_WALL_T = 2.4          # +X panel-mount wall (rigidity for hex nuts)
FLOOR_T = 2.0
LID_ROOF_T = 2.4
OUTER_FILLET_R = 2.5
OUTER_CHAMFER = 0.6

# Vertical stack-up
STANDOFF_H = 3.5           # Solder-pin clearance under PCB
Z_PCB_BOT = FLOOR_T + STANDOFF_H        # 5.5 mm
Z_PCB_TOP = Z_PCB_BOT + BOARD_T         # 7.1 mm
SPLIT_Z = 28.5                          # Base top / lid parting plane
LID_TOP_Z = SPLIT_Z + LID_ROOF_T        # 30.9 mm

# Derived interior / exterior extents
INT_X_MIN = -CLEAR_LEFT                 # -7.4
INT_X_MAX = BOARD_W + JACK_BAY_X        # 104.0
INT_Y_MIN = -CLEAR_Y                    # -1.2
INT_Y_MAX = BOARD_H + CLEAR_Y           # 63.2

EXT_X_MIN = INT_X_MIN - WALL_T          # -9.4
EXT_X_MAX = INT_X_MAX + JACK_WALL_T     # 106.4  -> 115.8 mm total X
EXT_Y_MIN = INT_Y_MIN - WALL_T          # -3.2
EXT_Y_MAX = INT_Y_MAX + WALL_T          # 65.2   -> 68.4 mm total Y

EXT_W = EXT_X_MAX - EXT_X_MIN
EXT_H = EXT_Y_MAX - EXT_Y_MIN
EXT_CX = 0.5 * (EXT_X_MIN + EXT_X_MAX)
EXT_CY = 0.5 * (EXT_Y_MIN + EXT_Y_MAX)

INT_W = INT_X_MAX - INT_X_MIN
INT_H = INT_Y_MAX - INT_Y_MIN
INT_CX = 0.5 * (INT_X_MIN + INT_X_MAX)
INT_CY = 0.5 * (INT_Y_MIN + INT_Y_MAX)

# Lid stepped alignment lip
LIP_DEPTH = 1.5
LIP_THICK = 1.2
LIP_CLEAR = 0.25

# PCB Mounting holes H1..H4 in enclosure (bx, by) coords
MOUNT_HOLES = [
    (4.5, BOARD_H - 4.5),    # H1: (4.5, 57.5)
    (80.5, BOARD_H - 4.5),   # H2: (80.5, 57.5)
    (4.5, BOARD_H - 57.5),   # H3: (4.5, 4.5)
    (80.5, BOARD_H - 57.5),  # H4: (80.5, 4.5)
]

# Independent PCB standoffs (M3x6 self-tapping into short base standoffs)
PCB_STANDOFF_OD = 6.4
M3_PILOT_D = 2.75          # Self-tapping pilot in printed bosses
PCB_PILOT_DEPTH = 4.5      # Z = 1.0..5.5 (1.0 mm solid floor below)

# Independent corner lid screw columns (in base corners, top-entry M3x12 screws)
LID_COL_OD = 7.2           # R=3.6 -> leaves 0.2 mm clear to PCB left edge (x=0)
LID_SCREW_HOLES = [
    (-3.8, 2.4),
    (-3.8, 59.6),
    (100.4, 2.4),
    (100.4, 59.6),
]
LID_PILOT_DEPTH = 12.0     # Accepts M3x12 mm self-tapping screws
LID_BOSS_PAD_DROP = 2.0    # Local lid underside pad thickness (columns stop at 26.5)
M3_CLEAR_D = 3.4
M3_CBORE_D = 6.2
M3_CBORE_DEPTH = 2.2       # From LID_TOP_Z downward (45 deg cone when flipped!)

# Rubber foot recesses on underside (Ø8.5 x 0.5 mm, under solid corner columns)
FOOT_D = 8.5
FOOT_DEPTH = 0.5
FOOT_POSITIONS = [
    (-2.0, 4.0),
    (99.0, 4.0),
    (-2.0, 58.0),
    (99.0, 58.0),
]

# Panel-mount jacks on +X wall (aligned with J1=48.0 and J3=20.0; USB-C nudged for column wrench room)
Z_JACK = 16.5
USBC_Y = 46.5
USBC_BORE_D = 11.8         # User spec: 11..13.5 mm drill, ~14 mm nut/flange
DC_Y = 20.0
DC_BORE_D = 8.3            # DC-022B M8 barrel jack

# Pico W micro-USB service slot on +Y wall (center bx=21.89)
USB_SLOT_X = 21.89
USB_SLOT_Z = 19.8          # Accommodates both 8.5 mm and 11 mm female headers
USB_SLOT_W = 13.5
USB_SLOT_H = 9.5
USB_SLOT_R = 2.0

# 5V Power LED D4 viewing hole in lid
LED_X = 67.23
LED_Y = 41.5
LED_HOLE_D = 5.2

# Passive cooling vents
LID_VENT_XS = [44.0 + i * 4.6 for i in range(5)]   # 44.0 .. 62.4
LID_VENT_Y = 31.0
LID_VENT_LEN = 14.0
LID_VENT_W = 2.2

SIDE_VENT_XS = [46.0 + i * 10.5 for i in range(4)]  # 46.0 .. 77.5
SIDE_VENT_Z = 11.0
SIDE_VENT_W = 8.0
SIDE_VENT_H = 2.2


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_rounded_box(w: float, h: float, d: float, r: float, cx: float, cy: float, z0: float):
    with BuildPart(mode=Mode.PRIVATE) as bp:
        with BuildSketch(Plane.XY.offset(z0)):
            with Locations((cx, cy)):
                RectangleRounded(w, h, r)
        extrude(amount=d)
    return bp.part


def _make_teardrop_bore_x(cy: float, cz: float, dia: float, x_start: float, length: float, peak_extra: float):
    """Horizontal cylinder along +X with a subtle 45-degree teardrop crown at +Z."""
    r = dia / 2.0
    # Build 2D teardrop profile in YZ plane (local X = Y, local Y = Z)
    # Tangent points at +/-45 deg from vertical (+Z)
    dx = r * 0.70710678
    dz = r * 0.70710678
    peak_z = min(r * 1.41421356, r + peak_extra)
    with BuildPart(mode=Mode.PRIVATE) as bp:
        with Locations((x_start, cy, cz)):
            with Locations(Rot(0, 90, 0)):
                # Note: Rot(0,90,0) maps local +Z -> +X, local +X -> -Z, local +Y -> +Y
                Cylinder(radius=r, height=length, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Add 45-degree flat-topped crown wedge pointing to +Z
        with BuildSketch(Plane.YZ.offset(x_start)):
            Polygon(
                [
                    (cy - dx, cz + dz),
                    (cy + dx, cz + dz),
                    (cy + dx - (peak_z - dz), cz + peak_z),
                    (cy - dx + (peak_z - dz), cz + peak_z),
                ],
                align=None,
            )
        extrude(amount=length)
    return bp.part


def _safe_chamfer_outer_z(part, z_val: float, dist: float):
    edges = [
        e for e in part.edges()
        if abs(e.bounding_box().min.Z - z_val) < 0.05
        and abs(e.bounding_box().max.Z - z_val) < 0.05
        and (
            e.bounding_box().size.X > 1.0 or e.bounding_box().size.Y > 1.0
        )
    ]
    if edges:
        try:
            return chamfer(edges, dist)
        except Exception:
            return part
    return part


def _make_lid_lip_ring() -> Compound:
    """Create stepped perimeter alignment lip extending downward from SPLIT_Z."""
    lip_x_min = INT_X_MIN + LIP_CLEAR
    lip_x_max = INT_X_MAX - LIP_CLEAR
    lip_y_min = INT_Y_MIN + LIP_CLEAR
    lip_y_max = INT_Y_MAX - LIP_CLEAR
    outer_w = lip_x_max - lip_x_min
    outer_h = lip_y_max - lip_y_min
    inner_w = outer_w - 2.0 * LIP_THICK
    inner_h = outer_h - 2.0 * LIP_THICK
    cx = 0.5 * (lip_x_min + lip_x_max)
    cy = 0.5 * (lip_y_min + lip_y_max)
    r_out = max(0.5, OUTER_FILLET_R - WALL_T - LIP_CLEAR)
    r_in = max(0.3, r_out - LIP_THICK)

    with BuildPart(mode=Mode.PRIVATE) as bp:
        with BuildSketch(Plane.XY.offset(SPLIT_Z - LIP_DEPTH)):
            with Locations((cx, cy)):
                RectangleRounded(outer_w, outer_h, r_out)
                RectangleRounded(inner_w, inner_h, r_in, mode=Mode.SUBTRACT)
        extrude(amount=LIP_DEPTH)
    return bp.part


# ---------------------------------------------------------------------------
# Base Builder
# ---------------------------------------------------------------------------
def build_striker_base():
    with BuildPart() as base:
        # Outer solid block (filleted verticals before cutting cavity/vents)
        outer = _make_rounded_box(EXT_W, EXT_H, SPLIT_Z, OUTER_FILLET_R, EXT_CX, EXT_CY, 0.0)
        base.part = outer

        # Subtle bottom outer chamfer
        base.part = _safe_chamfer_outer_z(base.part, 0.0, OUTER_CHAMFER)

        # Hollow interior cavity
        r_in = max(0.6, OUTER_FILLET_R - WALL_T)
        cavity = _make_rounded_box(INT_W, INT_H, SPLIT_Z - FLOOR_T + 1.0, r_in, INT_CX, INT_CY, FLOOR_T)
        base.part = base.part - cavity

        # 4x Independent PCB standoffs (M3x6 self-tapping, overlapped 0.5 mm into floor)
        for mx, my in MOUNT_HOLES:
            with BuildPart(mode=Mode.PRIVATE) as post:
                with Locations((mx, my, FLOOR_T - 0.5)):
                    Cylinder(
                        radius=PCB_STANDOFF_OD / 2.0,
                        height=STANDOFF_H + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                with Locations((mx, my, Z_PCB_BOT - PCB_PILOT_DEPTH)):
                    Cylinder(
                        radius=M3_PILOT_D / 2.0,
                        height=PCB_PILOT_DEPTH + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                        mode=Mode.SUBTRACT,
                    )
            base.part = base.part + post.part

        # 4x Corner lid screw columns (merged into walls, top-entry M3x12 self-tapping)
        # Stop at SPLIT_Z - LID_BOSS_PAD_DROP so lid's underside corner pads seat flush!
        col_top_z = SPLIT_Z - LID_BOSS_PAD_DROP
        col_h = col_top_z - (FLOOR_T - 0.5)
        for cx, cy in LID_SCREW_HOLES:
            near_x = INT_X_MIN if cx < INT_CX else INT_X_MAX
            near_y = INT_Y_MIN if cy < INT_CY else INT_Y_MAX
            with BuildPart(mode=Mode.PRIVATE) as col:
                with Locations((cx, cy, FLOOR_T - 0.5)):
                    Cylinder(
                        radius=LID_COL_OD / 2.0,
                        height=col_h,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                wx = 0.5 * (cx + near_x)
                wy = 0.5 * (cy + near_y)
                with Locations((wx, cy, (FLOOR_T - 0.5) + col_h / 2.0)):
                    Box(abs(cx - near_x) + 0.5, LID_COL_OD, col_h)
                with Locations((cx, wy, (FLOOR_T - 0.5) + col_h / 2.0)):
                    Box(LID_COL_OD, abs(cy - near_y) + 0.5, col_h)
            base.part = base.part + col.part

        # Cut lid screw pilot bores after merging columns
        for cx, cy in LID_SCREW_HOLES:
            with BuildPart(mode=Mode.PRIVATE) as pilot:
                with Locations((cx, cy, col_top_z - LID_PILOT_DEPTH)):
                    Cylinder(
                        radius=M3_PILOT_D / 2.0,
                        height=LID_PILOT_DEPTH + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
            base.part = base.part - pilot.part

        # Underside adhesive rubber foot recesses
        for fx, fy in FOOT_POSITIONS:
            with BuildPart(mode=Mode.PRIVATE) as foot:
                with Locations((fx, fy, -0.1)):
                    Cylinder(radius=FOOT_D / 2.0, height=FOOT_DEPTH + 0.1, align=(Align.CENTER, Align.CENTER, Align.MIN))
            base.part = base.part - foot.part

        # +X Panel-mount jack bores (with 45-degree teardrop top for support-free printing)
        usbc_cutter = _make_teardrop_bore_x(USBC_Y, Z_JACK, USBC_BORE_D, INT_X_MAX - 0.5, JACK_WALL_T + 1.5, 0.6)
        dc_cutter = _make_teardrop_bore_x(DC_Y, Z_JACK, DC_BORE_D, INT_X_MAX - 0.5, JACK_WALL_T + 1.5, 0.4)
        base.part = base.part - usbc_cutter - dc_cutter

        # Debossed labels on outer +X wall face ("5V" above USB-C, "SOL" above DC-022B)
        label_plane = Plane.YZ.offset(EXT_X_MAX + 0.1)
        for txt, ly, lz in [("5V", USBC_Y, 24.4), ("SOL", DC_Y, 23.8)]:
            with BuildPart(mode=Mode.PRIVATE) as lbl:
                with BuildSketch(label_plane):
                    with Locations((ly, lz)):
                        Text(txt, font_size=3.6, align=(Align.CENTER, Align.CENTER))
                extrude(amount=-0.5)
            base.part = base.part - lbl.part

        # Pico W micro-USB service slot on +Y wall
        usb_plane = Plane(origin=(USB_SLOT_X, INT_Y_MAX - 0.5, USB_SLOT_Z), x_dir=(1, 0, 0), z_dir=(0, 1, 0))
        with BuildPart(mode=Mode.PRIVATE) as usb_cut:
            with BuildSketch(usb_plane):
                RectangleRounded(USB_SLOT_W, USB_SLOT_H, USB_SLOT_R)
            extrude(amount=WALL_T + 1.5)
        base.part = base.part - usb_cut.part

        # Side intake vent slots on -Y wall (z_dir=(0,-1,0) => local +Y = world +Z!)
        vent_plane = Plane(origin=(0.0, EXT_Y_MIN - 0.5, 0.0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
        with BuildPart(mode=Mode.PRIVATE) as vents:
            with BuildSketch(vent_plane):
                for vx in SIDE_VENT_XS:
                    with Locations((vx, SIDE_VENT_Z)):
                        SlotOverall(SIDE_VENT_W, SIDE_VENT_H)
            extrude(amount=-(WALL_T + 1.5))
        base.part = base.part - vents.part

    part = base.part
    part.label = "striker_base"
    part.color = Color(0.22, 0.24, 0.27, 1.0)
    return part


# ---------------------------------------------------------------------------
# Lid Builder
# ---------------------------------------------------------------------------
def build_striker_lid():
    with BuildPart() as lid:
        # Solid lid plate (Z = SPLIT_Z .. LID_TOP_Z)
        plate = _make_rounded_box(EXT_W, EXT_H, LID_ROOF_T, OUTER_FILLET_R, EXT_CX, EXT_CY, SPLIT_Z)
        lid.part = plate

        # Subtle top outer chamfer
        lid.part = _safe_chamfer_outer_z(lid.part, LID_TOP_Z, OUTER_CHAMFER)

        # Stepped alignment lip descending into base (Z = SPLIT_Z-LIP_DEPTH .. SPLIT_Z)
        lip = _make_lid_lip_ring()
        # Notch lip cleanly away from the 4 corner lid screw columns & wall blends
        for cx, cy in LID_SCREW_HOLES:
            near_x = INT_X_MIN if cx < INT_CX else INT_X_MAX
            near_y = INT_Y_MIN if cy < INT_CY else INT_Y_MAX
            ncx = 0.5 * (cx + near_x)
            ncy = 0.5 * (cy + near_y)
            nw = abs(cx - near_x) + LID_COL_OD + 2.0
            nh = abs(cy - near_y) + LID_COL_OD + 2.0
            with BuildPart(mode=Mode.PRIVATE) as notch:
                with Locations((ncx, ncy, SPLIT_Z - LIP_DEPTH / 2.0)):
                    Box(nw, nh, LIP_DEPTH + 1.0)
            lip = lip - notch.part
        # Notch lip cleanly away from +Y micro-USB slot span
        with BuildPart(mode=Mode.PRIVATE) as lip_notch:
            with Locations((USB_SLOT_X, INT_Y_MAX - 1.0, SPLIT_Z - LIP_DEPTH / 2.0)):
                Box(USB_SLOT_W + 4.0, 5.0, LIP_DEPTH + 1.0)
        lip = lip - lip_notch.part
        lid.part = lid.part + lip

        # Local thickened corner screw boss pads on underside of lid (seat flush on base columns)
        for cx, cy in LID_SCREW_HOLES:
            with BuildPart(mode=Mode.PRIVATE) as pad:
                with Locations((cx, cy, SPLIT_Z - LID_BOSS_PAD_DROP)):
                    Cylinder(
                        radius=LID_COL_OD / 2.0,
                        height=LID_BOSS_PAD_DROP + 0.05,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
            lid.part = lid.part + pad.part

        # Top-entry M3 clearance holes + self-supporting 45-degree counterbores
        for cx, cy in LID_SCREW_HOLES:
            with BuildPart(mode=Mode.PRIVATE) as bore:
                with Locations((cx, cy, LID_TOP_Z - M3_CBORE_DEPTH)):
                    Cylinder(
                        radius=M3_CBORE_D / 2.0,
                        height=M3_CBORE_DEPTH + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                cone_h = (M3_CBORE_D - M3_CLEAR_D) / 2.0
                with Locations((cx, cy, LID_TOP_Z - M3_CBORE_DEPTH - cone_h)):
                    Cone(
                        bottom_radius=M3_CLEAR_D / 2.0,
                        top_radius=M3_CBORE_D / 2.0,
                        height=cone_h,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                with Locations((cx, cy, SPLIT_Z - LID_BOSS_PAD_DROP - 0.5)):
                    Cylinder(
                        radius=M3_CLEAR_D / 2.0,
                        height=LID_ROOF_T + LID_BOSS_PAD_DROP + 1.0,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
            lid.part = lid.part - bore.part

        # 5V Power LED viewing hole with top chamfer
        with BuildPart(mode=Mode.PRIVATE) as led_cut:
            with Locations((LED_X, LED_Y, SPLIT_Z - 0.5)):
                Cylinder(radius=LED_HOLE_D / 2.0, height=LID_ROOF_T + 1.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        lid.part = lid.part - led_cut.part
        # Chamfer top rim of LED hole
        led_edges = [
            e for e in lid.part.edges()
            if abs(e.bounding_box().min.Z - LID_TOP_Z) < 0.05
            and abs(e.bounding_box().center().X - LED_X) < 0.5
            and abs(e.bounding_box().center().Y - LED_Y) < 0.5
        ]
        if led_edges:
            try:
                lid.part = chamfer(led_edges, 0.5)
            except Exception:
                pass

        # 5x Top exhaust vent slots over power/boost/MOSFET zone
        with BuildPart(mode=Mode.PRIVATE) as vents:
            with BuildSketch(Plane.XY.offset(SPLIT_Z - 0.5)):
                for vx in LID_VENT_XS:
                    with Locations((vx, LID_VENT_Y)):
                        SlotOverall(LID_VENT_LEN, LID_VENT_W, rotation=90)
            extrude(amount=LID_ROOF_T + 1.5)
        lid.part = lid.part - vents.part

    part = lid.part
    part.label = "striker_lid"
    part.color = Color(0.32, 0.35, 0.40, 1.0)
    return part


# ---------------------------------------------------------------------------
# Reference Mockup Solids (Fit-Check Assembly ONLY)
# ---------------------------------------------------------------------------
def build_reference_parts() -> list:
    parts = []

    # 1. Striker PCB (85 x 62 x 1.6 mm with 4x Ø3.2 mm mounting holes)
    with BuildPart(mode=Mode.PRIVATE) as pcb:
        with Locations((BOARD_W / 2.0, BOARD_H / 2.0, Z_PCB_BOT + BOARD_T / 2.0)):
            Box(BOARD_W, BOARD_H, BOARD_T)
        for mx, my in MOUNT_HOLES:
            with Locations((mx, my, Z_PCB_BOT - 0.5)):
                Cylinder(radius=1.6, height=BOARD_T + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    p = pcb.part
    p.label = "striker_pcb"
    p.color = Color(0.08, 0.42, 0.18, 1.0)
    parts.append(p)

    # 2. U1 Pico W (in 8.5 mm female headers -> top at Z_PCB_TOP + 13.0)
    with BuildPart(mode=Mode.PRIVATE) as u1:
        with Locations((21.89, 33.37, Z_PCB_TOP + 6.5)):
            Box(21.0, 51.0, 13.0)
    p = u1.part
    p.label = "U1_PicoW"
    p.color = Color(0.10, 0.55, 0.25, 1.0)
    parts.append(p)

    # 3. Q1 IRLB8721 TO-220-3 (tallest part ~19.5 mm)
    with BuildPart(mode=Mode.PRIVATE) as q1:
        with Locations((68.54, 5.95, Z_PCB_TOP + 9.75)):
            Box(10.0, 4.4, 19.5)
    p = q1.part
    p.label = "Q1_IRLB8721"
    p.color = Color(0.15, 0.15, 0.18, 1.0)
    parts.append(p)

    # 4. C1 1000uF 16V electrolytic (Ø10 x 16 mm)
    with BuildPart(mode=Mode.PRIVATE) as c1:
        with Locations((55.5, 13.5, Z_PCB_TOP)):
            Cylinder(radius=5.0, height=16.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = c1.part
    p.label = "C1_1000uF"
    p.color = Color(0.12, 0.20, 0.52, 1.0)
    parts.append(p)

    # 5. U2 Optional Pololu U3V16F12 boost (8.1 x 13.1 x 14.5 mm on female header)
    with BuildPart(mode=Mode.PRIVATE) as u2:
        with Locations((44.54, 28.95, Z_PCB_TOP + 7.25)):
            Box(8.1, 13.1, 14.5)
    p = u2.part
    p.label = "U2_Boost"
    p.color = Color(0.12, 0.45, 0.22, 1.0)
    parts.append(p)

    # 6. J1 (5V_USB_IN) & J3 (SOLENOID) 5.08 mm screw terminals
    for name, jy in [("J1_5V_IN", 47.96), ("J3_SOLENOID", 19.96)]:
        with BuildPart(mode=Mode.PRIVATE) as j:
            with Locations((77.5, jy, Z_PCB_TOP + 5.25)):
                Box(9.2, 10.16, 10.5)
        p = j.part
        p.label = name
        p.color = Color(0.12, 0.50, 0.28, 1.0)
        parts.append(p)

    # 7. D4 5mm LED
    with BuildPart(mode=Mode.PRIVATE) as d4:
        with Locations((LED_X, LED_Y, Z_PCB_TOP)):
            Cylinder(radius=2.5, height=11.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = d4.part
    p.label = "D4_5V_LED"
    p.color = Color(0.20, 0.90, 0.30, 1.0)
    parts.append(p)

    # 8. Panel-mount USB-C jack mockup (flange outside +X wall, nut + body inside)
    with BuildPart(mode=Mode.PRIVATE) as usbc:
        # Outer flange
        with Locations((EXT_X_MAX, USBC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=7.0, height=3.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Threaded barrel through wall
        with Locations((INT_X_MAX, USBC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=5.7, height=JACK_WALL_T, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Internal hex nut (represented by Ø14.2 x 3 mm cylinder)
        with Locations((INT_X_MAX - 3.0, USBC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=7.1, height=3.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Internal body/strain relief (12 mm from nut inward -> ends at bx=89.0)
        with Locations((INT_X_MAX - 15.0, USBC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=5.5, height=12.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = usbc.part
    p.label = "USBC_Panel_Jack"
    p.color = Color(0.18, 0.18, 0.20, 1.0)
    parts.append(p)

    # 9. Panel-mount DC-022B 5.5x2.1mm barrel jack mockup
    with BuildPart(mode=Mode.PRIVATE) as dc:
        # Outer bezel/flange
        with Locations((EXT_X_MAX, DC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=5.5, height=2.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # M8 barrel through wall
        with Locations((INT_X_MAX, DC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=4.0, height=JACK_WALL_T, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Internal nut
        with Locations((INT_X_MAX - 2.5, DC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=5.5, height=2.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Internal body (ends at bx=90.0)
        with Locations((INT_X_MAX - 14.0, DC_Y, Z_JACK)):
            with Locations(Rot(0, 90, 0)):
                Cylinder(radius=4.5, height=11.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = dc.part
    p.label = "DC022B_Barrel_Jack"
    p.color = Color(0.65, 0.65, 0.68, 1.0)
    parts.append(p)

    return parts


def _export_step_safe(shape, out_path: pathlib.Path) -> None:
    """Export STEP preserving XCAF colors/labels; avoids build123d 0.12 Writer bug."""
    from OCP.Interface import Interface_Static
    from OCP.STEPCAFControl import STEPCAFControl_Controller, STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_Controller, STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

    STEPCAFControl_Controller.Init_s()
    STEPControl_Controller.Init_s()
    Interface_Static.SetIVal_s("write.step.schema", 4)  # AP214
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    Interface_Static.SetIVal_s("write.surfacecurve.mode", 1)

    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    color_tool = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    children = list(getattr(shape, "children", ()) or ())
    if children:
        assy = shape_tool.NewShape()
        assy_name = getattr(shape, "label", "") or ""
        if assy_name:
            TDataStd_Name.Set_s(assy, TCollection_ExtendedString(assy_name))
        for ch in children:
            ch_lbl = shape_tool.AddShape(ch.wrapped, False)
            ch_name = getattr(ch, "label", "") or ""
            if ch_name:
                TDataStd_Name.Set_s(ch_lbl, TCollection_ExtendedString(ch_name))
            col = getattr(ch, "color", None)
            if col is not None:
                rgb = tuple(col)[:3]
                qc = Quantity_Color(float(rgb[0]), float(rgb[1]), float(rgb[2]), Quantity_TOC_RGB)
                color_tool.SetColor(ch_lbl, qc, XCAFDoc_ColorType.XCAFDoc_ColorGen)
            shape_tool.AddComponent(assy, ch_lbl, TopLoc_Location())
    else:
        lbl = shape_tool.AddShape(shape.wrapped, False)
        lbl_name = getattr(shape, "label", "") or ""
        if lbl_name:
            TDataStd_Name.Set_s(lbl, TCollection_ExtendedString(lbl_name))
        col = getattr(shape, "color", None)
        if col is not None:
            rgb = tuple(col)[:3]
            qc = Quantity_Color(float(rgb[0]), float(rgb[1]), float(rgb[2]), Quantity_TOC_RGB)
            color_tool.SetColor(lbl, qc, XCAFDoc_ColorType.XCAFDoc_ColorGen)
    shape_tool.UpdateAssemblies()

    writer = STEPCAFControl_Writer()
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    writer.SetLayerMode(True)
    if not writer.Transfer(doc, STEPControl_StepModelType.STEPControl_AsIs):
        raise RuntimeError(f"STEPCAFControl_Writer.Transfer failed for {out_path}")
    status = writer.Write(str(out_path))
    if int(status) != 1:  # IFSelect_RetDone == 1
        raise RuntimeError(f"STEPCAFControl_Writer.Write failed (status={status}) for {out_path}")


def _export_3mf_from_stl(stl_path: pathlib.Path, out_3mf: pathlib.Path) -> None:
    """Write a clean, valid 3MF (Core Specification 1.2) archive from an STL mesh."""
    import zipfile
    import trimesh

    mesh = trimesh.load_mesh(str(stl_path))
    verts = mesh.vertices
    faces = mesh.faces
    v_lines = [f'          <vertex x="{v[0]:.6f}" y="{v[1]:.6f}" z="{v[2]:.6f}"/>' for v in verts]
    t_lines = [f'          <triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>' for f in faces]
    model_xml = "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        '  <resources>',
        f'    <object id="1" name="{out_3mf.stem}" type="model">',
        '      <mesh>',
        '        <vertices>',
        *v_lines,
        '        </vertices>',
        '        <triangles>',
        *t_lines,
        '        </triangles>',
        '      </mesh>',
        '    </object>',
        '  </resources>',
        '  <build>',
        '    <item objectid="1"/>',
        '  </build>',
        '</model>',
    ])
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '</Types>\n'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )
    with zipfile.ZipFile(str(out_3mf), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)


def build_all(export: bool = True):
    base = build_striker_base()
    lid = build_striker_lid()

    # Flipped lid sitting flat on Z=0 (top exterior face down) for zero-support printing
    lid_print = lid.moved(Rot(180, 0, 0))
    lid_print = lid_print.moved(Location((0.0, 0.0, -lid_print.bounding_box().min.Z)))
    lid_print.label = "striker_lid_print"
    lid_print.color = lid.color

    if export:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        _export_step_safe(base, OUT_DIR / "striker_base.step")
        export_stl(base, str(OUT_DIR / "striker_base.stl"), tolerance=0.05, angular_tolerance=0.1)
        _export_3mf_from_stl(OUT_DIR / "striker_base.stl", OUT_DIR / "striker_base.3mf")

        _export_step_safe(lid_print, OUT_DIR / "striker_lid_print.step")
        export_stl(lid_print, str(OUT_DIR / "striker_lid_print.stl"), tolerance=0.05, angular_tolerance=0.1)
        _export_3mf_from_stl(OUT_DIR / "striker_lid_print.stl", OUT_DIR / "striker_lid_print.3mf")

        _export_step_safe(Compound(label="striker_enclosure_printable", children=[base, lid]), OUT_DIR / "striker_enclosure_printable.step")
        ref_parts = build_reference_parts()
        full_assy = Compound(label="striker_enclosure_assembly", children=[base, lid, *ref_parts])
        _export_step_safe(full_assy, OUT_DIR / "striker_enclosure_assembly.step")
        return base, lid, lid_print, full_assy

    ref_parts = build_reference_parts()
    full_assy = Compound(label="striker_enclosure_assembly", children=[base, lid, *ref_parts])
    return base, lid, lid_print, full_assy


# For GemCAD cadquery_or_build123d_execute inspection
base, lid, lid_print, result = build_all(export=True)

if __name__ == "__main__":
    bb = result.bounding_box()
    print(f"Striker enclosure built: {EXT_W:.1f} x {EXT_H:.1f} x {LID_TOP_Z:.1f} mm (outer shell)")
    print(f"Full assembly bbox: X={bb.size.X:.2f} Y={bb.size.Y:.2f} Z={bb.size.Z:.2f} mm")
    print(f"Base print bbox Z: {base.bounding_box().min.Z:.2f}..{base.bounding_box().max.Z:.2f}")
    print(f"Lid print bbox Z:  {lid_print.bounding_box().min.Z:.2f}..{lid_print.bounding_box().max.Z:.2f}")
    print(f"Wrote outputs to {OUT_DIR}")
