#!/usr/bin/env python3
"""Generate parametric 3D-printable enclosure CAD files for the Sensor Node.

Uses Build123d (OpenCASCADE) to produce support-free FDM parts sized generously
for basement mounting, housing the 98.0 x 68.0 x 1.6 mm Sensor PCB plus an
internal bay for the Google Nest Chime Connector puck, 24V AC drop-in cable
entry with zip-tie strain relief, HV/LV galvanic isolation baffle, and ample
convection cooling around the R5 (30 Ohm 10W) ceramic cement load resistor.

Coordinate convention (matching KiCad F.Cu top view without mirroring):
  bx = kx
  by = BOARD_H - ky
  z  = 0.0 at bottom exterior of enclosure base

Outputs written to this directory:
  - sensor_base.step / .stl / .3mf
  - sensor_lid_print.step / .stl / .3mf   (flipped upside-down, top face on Z=0)
  - sensor_enclosure_printable.step       (assembled base + lid)
  - sensor_enclosure_assembly.step        (full colored fit-check w/ PCB + puck)

Run with GemCAD's Build123d venv:
  /home/czcollier/.gemini/antigravity/plugin_data/cad/venv/bin/python \
      hardware/sensor/enclosure/generate_enclosure.py
"""

from __future__ import annotations

import pathlib
from build123d import (
    Align,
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
    RectangleRounded,
    Rot,
    SlotOverall,
    chamfer,
    export_step,
    export_stl,
    extrude,
)

# ---------------------------------------------------------------------------
# Parametric Dimensions (mm)
# ---------------------------------------------------------------------------
OUT_DIR = pathlib.Path(__file__).resolve().parent

# PCB bounds (origin at PCB bottom-left: bx in [0, 98], by in [0, 68])
BOARD_W = 98.0
BOARD_H = 68.0
BOARD_T = 1.6

# Enclosure interior extents & walls
PUCK_BAY_W = 50.0          # Left bay for Nest Chime Connector puck + cable bends
RIGHT_MARGIN = 8.0         # Space right of PCB so corner lid bosses clear PCB
CLEAR_Y = 1.5
WALL_T = 2.4
FLOOR_T = 2.4
LID_ROOF_T = 2.4
OUTER_FILLET_R = 3.0
OUTER_CHAMFER = 0.6

# Vertical stack-up (generous 30 mm air headroom above PCB for R5 10W cooling)
STANDOFF_H = 4.0
Z_PCB_BOT = FLOOR_T + STANDOFF_H        # 6.4 mm
Z_PCB_TOP = Z_PCB_BOT + BOARD_T         # 8.0 mm
SPLIT_Z = 38.0                          # Base top / lid parting plane
LID_TOP_Z = SPLIT_Z + LID_ROOF_T        # 40.4 mm

INT_X_MIN = -PUCK_BAY_W                 # -50.0
INT_X_MAX = BOARD_W + RIGHT_MARGIN      # 106.0
INT_Y_MIN = -CLEAR_Y                    # -1.5
INT_Y_MAX = BOARD_H + CLEAR_Y           # 69.5

EXT_X_MIN = INT_X_MIN - WALL_T          # -52.4
EXT_X_MAX = INT_X_MAX + WALL_T          # 108.4  -> 160.8 mm total X
EXT_Y_MIN = INT_Y_MIN - WALL_T          # -3.9
EXT_Y_MAX = INT_Y_MAX + WALL_T          # 71.9   -> 75.8 mm total Y

EXT_W = EXT_X_MAX - EXT_X_MIN
EXT_H = EXT_Y_MAX - EXT_Y_MIN
EXT_CX = 0.5 * (EXT_X_MIN + EXT_X_MAX)
EXT_CY = 0.5 * (EXT_Y_MIN + EXT_Y_MAX)

INT_W = INT_X_MAX - INT_X_MIN
INT_H = INT_Y_MAX - INT_Y_MIN
INT_CX = 0.5 * (INT_X_MIN + INT_X_MAX)
INT_CY = 0.5 * (INT_Y_MIN + INT_Y_MAX)

# Lid stepped alignment lip
LIP_DEPTH = 2.0
LIP_THICK = 1.4
LIP_CLEAR = 0.25

# PCB mounting holes H1..H4 in enclosure (bx, by) coords
PCB_MOUNT_HOLES = [
    (4.5, BOARD_H - 4.5),    # H1: (4.5, 63.5)
    (93.5, BOARD_H - 4.5),   # H2: (93.5, 63.5)
    (4.5, BOARD_H - 63.5),   # H3: (4.5, 4.5)
    (93.5, BOARD_H - 63.5),  # H4: (93.5, 4.5)
]
PCB_STANDOFF_OD = 6.4
M3_PILOT_D = 2.75
PCB_PILOT_DEPTH = 5.0      # Accepts M3x6 mm self-tapping screws

# Independent corner lid screw columns (inside base outer corners)
LID_COL_OD = 7.6           # R=3.8 -> leaves 0.2 mm clear to PCB right edge (x=98)
LID_SCREW_HOLES = [
    (-46.0, 2.5),
    (-46.0, 65.5),
    (102.0, 2.5),
    (102.0, 65.5),
]
LID_PILOT_DEPTH = 12.0     # Accepts M3x12 mm self-tapping screws
LID_BOSS_PAD_DROP = 2.2    # Local lid underside boss thickness below SPLIT_Z
M3_CLEAR_D = 3.4
M3_CBORE_D = 6.2
M3_CBORE_DEPTH = 2.2       # From LID_TOP_Z downward (45 deg cone when flipped!)

# Wall-mounting ears (-X and +X ends, centered at by=34.0 clear of cable & RF)
EAR_THICK = 4.0
EAR_WIDTH = 20.0
EAR_EXT = 13.0
EAR_Y = 34.0
EAR_HOLE_D = 4.5           # #8 wood / drywall screw
EAR_FILLET_R = 5.0

# 24V AC drop-in cable entry (-X wall, aligned with J1 at by=49.5)
CABLE_Y = 49.5
CABLE_SLOT_W = 9.0
CABLE_BOT_Z = 18.0         # U-slot bottom center at Z=18.0+4.5=22.5 -> bottom at 18.0
TONGUE_BOT_Z = 27.0        # Lid tongue closes top down to Z=27.0 -> 9x9 mm opening

# Galvanic isolation baffle (center of 5.0 mm barrier x in [50.3, 55.3])
BAFFLE_X = 52.8
BAFFLE_T = 1.8
BASE_RIB_H = 2.5           # Z = 2.4..4.9 (1.5 mm clear under PCB underside)
LID_BAFFLE_BOT_Z = 19.0
U2_NOTCH_Y_MIN = 29.0
U2_NOTCH_Y_MAX = 40.0
U2_NOTCH_TOP_Z = 24.0

# Cooling vents aligned with R5 (30 Ohm 10W: bx in [16.25, 26.25], by in [10, 58])
R5_CX = 21.25
LID_VENT_YS = [12.0 + i * 6.0 for i in range(8)]  # 12.0 .. 54.0
LID_VENT_LEN_X = 16.0
LID_VENT_W_Y = 3.0

SIDE_VENT_XS = [12.0, 22.0, 32.0]
SIDE_VENT_Z = 12.0
SIDE_VENT_W = 8.0
SIDE_VENT_H = 2.5

# Pico W micro-USB power cutout (+Y wall, center bx=76.89)
USB_SLOT_X = 76.89
USB_SLOT_Z = 21.0
USB_SLOT_W = 15.0
USB_SLOT_H = 10.5
USB_SLOT_R = 2.5

# RING LED D1 viewing hole in lid
LED_X = 43.23
LED_Y = 36.0
LED_HOLE_D = 5.4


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


def _safe_chamfer_outer_z(part, z_val: float, dist: float):
    edges = [
        e for e in part.edges()
        if abs(e.bounding_box().min.Z - z_val) < 0.05
        and abs(e.bounding_box().max.Z - z_val) < 0.05
        and (e.bounding_box().size.X > 1.0 or e.bounding_box().size.Y > 1.0)
    ]
    if edges:
        try:
            return chamfer(edges, dist)
        except Exception:
            return part
    return part


def _make_lid_lip_ring():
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
def build_sensor_base():
    with BuildPart() as base:
        # Outer solid shell
        base.part = _make_rounded_box(EXT_W, EXT_H, SPLIT_Z, OUTER_FILLET_R, EXT_CX, EXT_CY, 0.0)
        base.part = _safe_chamfer_outer_z(base.part, 0.0, OUTER_CHAMFER)

        # Basement wall-mounting ears on -X and +X ends
        for side in (-1, 1):
            if side < 0:
                ear_cx = EXT_X_MIN - EAR_EXT / 2.0 + 1.0  # slight overlap into wall
                hole_x = EXT_X_MIN - EAR_EXT / 2.0
            else:
                ear_cx = EXT_X_MAX + EAR_EXT / 2.0 - 1.0
                hole_x = EXT_X_MAX + EAR_EXT / 2.0

            with BuildPart(mode=Mode.PRIVATE) as ear:
                with BuildSketch(Plane.XY):
                    with Locations((ear_cx, EAR_Y)):
                        RectangleRounded(EAR_EXT + 2.0, EAR_WIDTH, EAR_FILLET_R)
                extrude(amount=EAR_THICK)
                with Locations((hole_x, EAR_Y, -0.5)):
                    Cylinder(
                        radius=EAR_HOLE_D / 2.0,
                        height=EAR_THICK + 1.0,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                        mode=Mode.SUBTRACT,
                    )
            base.part = base.part + ear.part

        # Hollow interior cavity
        r_in = max(0.6, OUTER_FILLET_R - WALL_T)
        cavity = _make_rounded_box(INT_W, INT_H, SPLIT_Z - FLOOR_T + 1.0, r_in, INT_CX, INT_CY, FLOOR_T)
        base.part = base.part - cavity

        # 4x Independent PCB mounting standoffs (M3x6 self-tapping)
        for mx, my in PCB_MOUNT_HOLES:
            with BuildPart(mode=Mode.PRIVATE) as so:
                with Locations((mx, my, FLOOR_T)):
                    Cylinder(
                        radius=PCB_STANDOFF_OD / 2.0,
                        height=STANDOFF_H,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                with Locations((mx, my, Z_PCB_BOT - PCB_PILOT_DEPTH)):
                    Cylinder(
                        radius=M3_PILOT_D / 2.0,
                        height=PCB_PILOT_DEPTH + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                        mode=Mode.SUBTRACT,
                    )
            base.part = base.part + so.part

        # 4x Corner lid screw columns (merged into walls, M3x12 self-tapping)
        # Stop at SPLIT_Z - LID_BOSS_PAD_DROP so lid's underside boss pads seat flush!
        col_top_z = SPLIT_Z - LID_BOSS_PAD_DROP
        col_h = col_top_z - FLOOR_T
        for cx, cy in LID_SCREW_HOLES:
            near_x = INT_X_MIN if cx < INT_CX else INT_X_MAX
            near_y = INT_Y_MIN if cy < INT_CY else INT_Y_MAX
            with BuildPart(mode=Mode.PRIVATE) as col:
                with Locations((cx, cy, FLOOR_T)):
                    Cylinder(
                        radius=LID_COL_OD / 2.0,
                        height=col_h,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                # Blend solidly to nearest X and Y walls so there are zero thin slivers
                wx = 0.5 * (cx + near_x)
                wy = 0.5 * (cy + near_y)
                with Locations((wx, cy, FLOOR_T + col_h / 2.0)):
                    Box(abs(cx - near_x) + 0.5, LID_COL_OD, col_h)
                with Locations((cx, wy, FLOOR_T + col_h / 2.0)):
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

        # Internal galvanic isolation floor rib along bx = 52.8 mm (below PCB)
        with BuildPart(mode=Mode.PRIVATE) as rib:
            with Locations((BAFFLE_X, 0.5 * (INT_Y_MIN + INT_Y_MAX), FLOOR_T + BASE_RIB_H / 2.0)):
                Box(BAFFLE_T, INT_H, BASE_RIB_H)
        base.part = base.part + rib.part

        # Internal Nest Chime Connector puck cradle (bx in [-48,-4], by in [0.5, 44.5])
        # Low 6.0 mm tall retaining walls with corner clearance for (-46, 2.5) column
        # and a 14 mm open lead pass-through on the +X side facing J2 (by=25.5).
        cradle_h = 6.0
        cradle_t = 1.8
        cradle_z = FLOOR_T + cradle_h / 2.0
        cradle_segs = [
            # Top wall (y = 44.5, spans x=-48..-4)
            (-26.0, 44.5, 44.0, cradle_t),
            # Bottom wall (y = 0.5, stops at x=-41.0 to clear (-46, 2.5) column)
            (-22.5, 0.5, 37.0, cradle_t),
            # Left wall (x = -48.0, spans y=8.5..44.5 to clear column)
            (-48.0, 26.5, cradle_t, 36.0),
            # Right wall split around 14 mm J2 pass-through (by = 18.5..32.5 open)
            (-4.0, 9.5, cradle_t, 18.0),
            (-4.0, 38.5, cradle_t, 12.0),
        ]
        for scx, scy, sw, sh in cradle_segs:
            with BuildPart(mode=Mode.PRIVATE) as seg:
                with Locations((scx, scy, cradle_z)):
                    Box(sw, sh, cradle_h)
            base.part = base.part + seg.part

        # Zip-tie strain-relief posts inside -X 24V AC cable entry (by=44 and 55)
        for py in (44.0, 55.0):
            with BuildPart(mode=Mode.PRIVATE) as post:
                with Locations((-42.0, py, FLOOR_T + 6.0)):
                    Box(4.0, 4.0, 12.0)
                # Zip-tie horizontal slot at base of post
                with Locations((-42.0, py, FLOOR_T + 2.5)):
                    Box(5.0, 2.0, 3.5, mode=Mode.SUBTRACT)
            base.part = base.part + post.part

        # 24V AC U-shaped drop-in cable entry slot in -X wall (by = 49.5)
        # Bottom rounded semicircular U from Z=18.0 to Z=22.5, straight sides to Z=39.0
        with BuildPart(mode=Mode.PRIVATE) as cable_cut:
            slot_r = CABLE_SLOT_W / 2.0
            with Locations((EXT_X_MIN - 0.5, CABLE_Y, CABLE_BOT_Z + slot_r)):
                with Locations(Rot(0, 90, 0)):
                    Cylinder(
                        radius=slot_r,
                        height=WALL_T + 1.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
            with Locations((EXT_X_MIN + WALL_T / 2.0, CABLE_Y, 0.5 * (CABLE_BOT_Z + slot_r + SPLIT_Z + 1.0))):
                Box(WALL_T + 1.5, CABLE_SLOT_W, (SPLIT_Z + 1.0) - (CABLE_BOT_Z + slot_r))
        base.part = base.part - cable_cut.part

        # Pico W micro-USB power cutout on +Y wall
        usb_plane = Plane(origin=(USB_SLOT_X, INT_Y_MAX - 0.5, USB_SLOT_Z), x_dir=(1, 0, 0), z_dir=(0, 1, 0))
        with BuildPart(mode=Mode.PRIVATE) as usb_cut:
            with BuildSketch(usb_plane):
                RectangleRounded(USB_SLOT_W, USB_SLOT_H, USB_SLOT_R)
            extrude(amount=WALL_T + 1.5)
        base.part = base.part - usb_cut.part

        # Lower side intake vent slots on BOTH -Y and +Y walls (aligned with R5)
        # z_dir=(0,-1,0) => local +Y = world +Z; extrude negative advances along +Y
        for wall_y0 in (EXT_Y_MIN - 0.5, INT_Y_MAX - 0.5):
            vp = Plane(origin=(0.0, wall_y0, 0.0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
            with BuildPart(mode=Mode.PRIVATE) as vents:
                with BuildSketch(vp):
                    for vx in SIDE_VENT_XS:
                        with Locations((vx, SIDE_VENT_Z)):
                            SlotOverall(SIDE_VENT_W, SIDE_VENT_H)
                extrude(amount=-(WALL_T + 1.5))
            base.part = base.part - vents.part

    part = base.part
    part.label = "sensor_base"
    part.color = Color(0.22, 0.24, 0.27, 1.0)
    return part


# ---------------------------------------------------------------------------
# Lid Builder
# ---------------------------------------------------------------------------
def build_sensor_lid():
    with BuildPart() as lid:
        # Solid lid plate (Z = SPLIT_Z .. LID_TOP_Z)
        lid.part = _make_rounded_box(EXT_W, EXT_H, LID_ROOF_T, OUTER_FILLET_R, EXT_CX, EXT_CY, SPLIT_Z)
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
        # Notch lip away from -X cable slot and +Y micro-USB cutout
        with BuildPart(mode=Mode.PRIVATE) as notches:
            with Locations((INT_X_MIN + 1.0, CABLE_Y, SPLIT_Z - LIP_DEPTH / 2.0)):
                Box(6.0, CABLE_SLOT_W + 2.0, LIP_DEPTH + 1.0)
            with Locations((USB_SLOT_X, INT_Y_MAX - 1.0, SPLIT_Z - LIP_DEPTH / 2.0)):
                Box(USB_SLOT_W + 4.0, 6.0, LIP_DEPTH + 1.0)
        lip = lip - notches.part
        lid.part = lid.part + lip

        # 24V AC cable slot closing tongue on -X side (closes U-slot to 9x9 mm opening)
        tongue_w = CABLE_SLOT_W - 0.5
        tongue_h = SPLIT_Z - TONGUE_BOT_Z
        with BuildPart(mode=Mode.PRIVATE) as tongue:
            with Locations((EXT_X_MIN + WALL_T / 2.0, CABLE_Y, TONGUE_BOT_Z + tongue_h / 2.0)):
                Box(WALL_T, tongue_w, tongue_h + 0.05)
        lid.part = lid.part + tongue.part

        # Local thickened corner screw boss pads on underside of lid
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
                # Top counterbore (Z = LID_TOP_Z - M3_CBORE_DEPTH .. LID_TOP_Z)
                with Locations((cx, cy, LID_TOP_Z - M3_CBORE_DEPTH)):
                    Cylinder(
                        radius=M3_CBORE_D / 2.0,
                        height=M3_CBORE_DEPTH + 0.5,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                # 45-degree cone narrowing downward (so when flipped top-down, it widens cleanly up!)
                cone_h = (M3_CBORE_D - M3_CLEAR_D) / 2.0  # 1.4 mm
                with Locations((cx, cy, LID_TOP_Z - M3_CBORE_DEPTH - cone_h)):
                    Cone(
                        bottom_radius=M3_CLEAR_D / 2.0,
                        top_radius=M3_CBORE_D / 2.0,
                        height=cone_h,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                # Clearance through-hole down through boss pad
                with Locations((cx, cy, SPLIT_Z - LID_BOSS_PAD_DROP - 0.5)):
                    Cylinder(
                        radius=M3_CLEAR_D / 2.0,
                        height=LID_ROOF_T + LID_BOSS_PAD_DROP + 1.0,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
            lid.part = lid.part - bore.part

        # Internal galvanic isolation baffle descending along bx = 52.8 mm
        baffle_h = SPLIT_Z - LID_BAFFLE_BOT_Z
        with BuildPart(mode=Mode.PRIVATE) as baffle:
            with Locations((BAFFLE_X, 0.5 * (INT_Y_MIN + INT_Y_MAX), LID_BAFFLE_BOT_Z + baffle_h / 2.0)):
                Box(BAFFLE_T, INT_H - 0.6, baffle_h + 0.05)
            # Notch over U2 (PC817) optocoupler
            notch_h = U2_NOTCH_TOP_Z - LID_BAFFLE_BOT_Z + 0.5
            notch_w = U2_NOTCH_Y_MAX - U2_NOTCH_Y_MIN
            notch_cy = 0.5 * (U2_NOTCH_Y_MIN + U2_NOTCH_Y_MAX)
            with Locations((BAFFLE_X, notch_cy, LID_BAFFLE_BOT_Z + notch_h / 2.0 - 0.5)):
                Box(BAFFLE_T + 1.0, notch_w, notch_h, mode=Mode.SUBTRACT)
        lid.part = lid.part + baffle.part

        # RING LED D1 viewing hole with top chamfer
        with BuildPart(mode=Mode.PRIVATE) as led_cut:
            with Locations((LED_X, LED_Y, SPLIT_Z - 0.5)):
                Cylinder(radius=LED_HOLE_D / 2.0, height=LID_ROOF_T + 1.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        lid.part = lid.part - led_cut.part
        led_edges = [
            e for e in lid.part.edges()
            if abs(e.bounding_box().min.Z - LID_TOP_Z) < 0.05
            and abs(e.bounding_box().center().X - LED_X) < 0.5
            and abs(e.bounding_box().center().Y - LED_Y) < 0.5
        ]
        if led_edges:
            try:
                lid.part = chamfer(led_edges, 0.6)
            except Exception:
                pass

        # Generous exhaust vent grille directly above R5 (30 Ohm 10W)
        with BuildPart(mode=Mode.PRIVATE) as vents:
            with BuildSketch(Plane.XY.offset(SPLIT_Z - 0.5)):
                for vy in LID_VENT_YS:
                    with Locations((R5_CX, vy)):
                        SlotOverall(LID_VENT_LEN_X, LID_VENT_W_Y)
            extrude(amount=LID_ROOF_T + 1.5)
        lid.part = lid.part - vents.part

    part = lid.part
    part.label = "sensor_lid"
    part.color = Color(0.32, 0.35, 0.40, 1.0)
    return part


# ---------------------------------------------------------------------------
# Reference Mockup Solids (Fit-Check Assembly ONLY)
# ---------------------------------------------------------------------------
def build_reference_parts() -> list:
    parts = []

    # 1. Sensor PCB (98 x 68 x 1.6 mm with 4x Ø3.2 mm mounting holes)
    with BuildPart(mode=Mode.PRIVATE) as pcb:
        with Locations((BOARD_W / 2.0, BOARD_H / 2.0, Z_PCB_BOT + BOARD_T / 2.0)):
            Box(BOARD_W, BOARD_H, BOARD_T)
        for mx, my in PCB_MOUNT_HOLES:
            with Locations((mx, my, Z_PCB_BOT - 0.5)):
                Cylinder(radius=1.6, height=BOARD_T + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    p = pcb.part
    p.label = "sensor_pcb"
    p.color = Color(0.08, 0.42, 0.18, 1.0)
    parts.append(p)

    # 2. R5 30 Ohm 10W ceramic cement resistor (48 x 10 x 10 mm elevated 4 mm above PCB)
    # Include axial wire leads down into pads (by=7.33 and 60.67) for physical connectivity.
    with BuildPart(mode=Mode.PRIVATE) as r5:
        with Locations((R5_CX, 34.0, Z_PCB_TOP + 4.0 + 5.0)):
            Box(10.0, 48.0, 10.0)
        for ly_pad, ly_body in [(7.33, 10.0), (60.67, 58.0)]:
            with Locations((R5_CX, ly_pad, Z_PCB_TOP)):
                Cylinder(radius=0.6, height=9.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
            with Locations((R5_CX, 0.5 * (ly_pad + ly_body), Z_PCB_TOP + 8.4)):
                Box(1.2, abs(ly_body - ly_pad) + 0.6, 1.2)
    p = r5.part
    p.label = "R5_30R_10W"
    p.color = Color(0.88, 0.87, 0.82, 1.0)
    parts.append(p)

    # 3. U1 Pico W (in 8.5 mm female headers)
    with BuildPart(mode=Mode.PRIVATE) as u1:
        with Locations((76.89, 37.87, Z_PCB_TOP + 6.5)):
            Box(21.0, 51.0, 13.0)
    p = u1.part
    p.label = "U1_PicoW"
    p.color = Color(0.10, 0.55, 0.25, 1.0)
    parts.append(p)

    # 4. J1 (24VAC_IN) & J2 (CHIME_CONN) 5.08 mm screw terminals
    for name, jy in [("J1_24VAC", 49.46), ("J2_CHIME", 25.46)]:
        with BuildPart(mode=Mode.PRIVATE) as j:
            with Locations((7.5, jy, Z_PCB_TOP + 5.25)):
                Box(9.2, 10.16, 10.5)
        p = j.part
        p.label = name
        p.color = Color(0.12, 0.50, 0.28, 1.0)
        parts.append(p)

    # 5. BR1 W10M bridge rectifier
    with BuildPart(mode=Mode.PRIVATE) as br1:
        with Locations((34.04, 38.46, Z_PCB_TOP)):
            Cylinder(radius=4.9, height=5.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = br1.part
    p.label = "BR1_W10M"
    p.color = Color(0.14, 0.14, 0.16, 1.0)
    parts.append(p)

    # 6. U2 PC817 optocoupler in DIP-4 socket
    with BuildPart(mode=Mode.PRIVATE) as u2:
        with Locations((52.81, 34.73, Z_PCB_TOP + 4.0)):
            Box(9.0, 6.6, 8.0)
    p = u2.part
    p.label = "U2_PC817"
    p.color = Color(0.15, 0.15, 0.18, 1.0)
    parts.append(p)

    # 7. D1 RING LED
    with BuildPart(mode=Mode.PRIVATE) as d1:
        with Locations((LED_X, LED_Y, Z_PCB_TOP)):
            Cylinder(radius=2.5, height=11.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = d1.part
    p.label = "D1_RING_LED"
    p.color = Color(0.92, 0.18, 0.15, 1.0)
    parts.append(p)

    # 8. C1 10uF 50V radial electrolytic
    with BuildPart(mode=Mode.PRIVATE) as c1:
        with Locations((40.5, 22.73, Z_PCB_TOP)):
            Cylinder(radius=3.15, height=11.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = c1.part
    p.label = "C1_10uF_50V"
    p.color = Color(0.15, 0.25, 0.58, 1.0)
    parts.append(p)

    # 9. Google Nest Chime Connector puck (Ø38 x 14 mm resting in left cradle)
    with BuildPart(mode=Mode.PRIVATE) as puck:
        with Locations((-26.0, 22.5, FLOOR_T)):
            Cylinder(radius=19.0, height=14.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    p = puck.part
    p.label = "Nest_Chime_Puck"
    p.color = Color(0.94, 0.94, 0.92, 1.0)
    parts.append(p)

    return parts


def _export_step_safe(shape, out_path: pathlib.Path) -> None:
    """Export STEP preserving XCAF colors/labels; avoids build123d 0.12 Writer bug."""
    from OCP.Interface import Interface_Static
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.STEPCAFControl import STEPCAFControl_Controller, STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_Controller, STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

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
    base = build_sensor_base()
    lid = build_sensor_lid()

    # Flipped lid sitting flat on Z=0 (top exterior face down) for zero-support printing
    lid_print = lid.moved(Rot(180, 0, 0))
    lid_print = lid_print.moved(Location((0.0, 0.0, -lid_print.bounding_box().min.Z)))
    lid_print.label = "sensor_lid_print"
    lid_print.color = lid.color

    if export:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        _export_step_safe(base, OUT_DIR / "sensor_base.step")
        export_stl(base, str(OUT_DIR / "sensor_base.stl"), tolerance=0.05, angular_tolerance=0.1)
        _export_3mf_from_stl(OUT_DIR / "sensor_base.stl", OUT_DIR / "sensor_base.3mf")

        _export_step_safe(lid_print, OUT_DIR / "sensor_lid_print.step")
        export_stl(lid_print, str(OUT_DIR / "sensor_lid_print.stl"), tolerance=0.05, angular_tolerance=0.1)
        _export_3mf_from_stl(OUT_DIR / "sensor_lid_print.stl", OUT_DIR / "sensor_lid_print.3mf")

        _export_step_safe(Compound(label="sensor_enclosure_printable", children=[base, lid]), OUT_DIR / "sensor_enclosure_printable.step")
        ref_parts = build_reference_parts()
        full_assy = Compound(label="sensor_enclosure_assembly", children=[base, lid, *ref_parts])
        _export_step_safe(full_assy, OUT_DIR / "sensor_enclosure_assembly.step")
        return base, lid, lid_print, full_assy

    ref_parts = build_reference_parts()
    full_assy = Compound(label="sensor_enclosure_assembly", children=[base, lid, *ref_parts])
    return base, lid, lid_print, full_assy


# For GemCAD cadquery_or_build123d_execute inspection
base, lid, lid_print, result = build_all(export=True)

if __name__ == "__main__":
    bb = result.bounding_box()
    print(f"Sensor enclosure built: {EXT_W:.1f} x {EXT_H:.1f} x {LID_TOP_Z:.1f} mm (outer body, excl. ears)")
    print(f"Full assembly bbox: X={bb.size.X:.2f} Y={bb.size.Y:.2f} Z={bb.size.Z:.2f} mm")
    print(f"Base print bbox Z: {base.bounding_box().min.Z:.2f}..{base.bounding_box().max.Z:.2f}")
    print(f"Lid print bbox Z:  {lid_print.bounding_box().min.Z:.2f}..{lid_print.bounding_box().max.Z:.2f}")
    print(f"Wrote outputs to {OUT_DIR}")
