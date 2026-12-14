"""Shared deterministic KiCad 8 project, schematic, PCB, and verification library.

Generates self-contained KiCad 8 files (.kicad_pro, .kicad_sch, .kicad_pcb)
for 2-layer through-hole PCBs ready for PCBJam and JLCPCB, plus a geometric
and electrical self-checker.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
import pathlib
import uuid
import zipfile

NAMESPACE = uuid.UUID("7f3b9a12-4c88-4e21-9b4a-d10e5c8a2901")


def det_uuid(scope: str, key: str) -> str:
    """Return a deterministic UUID string for reproducible KiCad files."""
    return str(uuid.uuid5(NAMESPACE, f"{scope}:{key}"))


def fmt(val: float) -> str:
    """Format a float cleanly without trailing zeroes."""
    rounded = round(val, 4)
    if abs(rounded) < 1e-9:
        rounded = 0.0
    s = f"{rounded:.4f}".rstrip("0").rstrip(".")
    return s if s else "0"


def dist_pt_to_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Minimum Euclidean distance from point (px, py) to segment (x1, y1)-(x2, y2)."""
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _ccw(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _segments_intersect(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> bool:
    """Return True if closed segments a1-a2 and b1-b2 intersect."""
    if (
        max(a1[0], a2[0]) < min(b1[0], b2[0]) - 1e-9
        or max(b1[0], b2[0]) < min(a1[0], a2[0]) - 1e-9
        or max(a1[1], a2[1]) < min(b1[1], b2[1]) - 1e-9
        or max(b1[1], b2[1]) < min(a1[1], a2[1]) - 1e-9
    ):
        return False
    d1 = _ccw(*a1, *a2, *b1)
    d2 = _ccw(*a1, *a2, *b2)
    d3 = _ccw(*b1, *b2, *a1)
    d4 = _ccw(*b1, *b2, *a2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True
    for pt, s1, s2 in ((b1, a1, a2), (b2, a1, a2), (a1, b1, b2), (a2, b1, b2)):
        if dist_pt_to_seg(pt[0], pt[1], s1[0], s1[1], s2[0], s2[1]) < 1e-9:
            return True
    return False


def dist_seg_to_seg(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> float:
    """Minimum Euclidean distance between two line segments."""
    if _segments_intersect(a1, a2, b1, b2):
        return 0.0
    return min(
        dist_pt_to_seg(a1[0], a1[1], b1[0], b1[1], b2[0], b2[1]),
        dist_pt_to_seg(a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]),
        dist_pt_to_seg(b1[0], b1[1], a1[0], a1[1], a2[0], a2[1]),
        dist_pt_to_seg(b2[0], b2[1], a1[0], a1[1], a2[0], a2[1]),
    )


def rotate_pt(x: float, y: float, angle_deg: float) -> tuple[float, float]:
    """Rotate point (x, y) around origin by angle_deg (KiCad PCB/Lib convention)."""
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def pcb_transform(lx: float, ly: float, fx: float, fy: float, angle_deg: float) -> tuple[float, float]:
    """Transform local footprint point to board coordinates (KiCad PCB angle convention).

    In KiCad PCB coordinates (+Y down), footprint rotation angle_deg is CCW on screen,
    which means rotating local (lx, ly) by -angle_deg in mathematical (+Y down) coordinates.
    """
    rx, ry = rotate_pt(lx, ly, -angle_deg)
    return (fx + rx, fy + ry)


# ---------------------------------------------------------------------------
# .kicad_pro (Project & JLCPCB 2-Layer Rules)
# ---------------------------------------------------------------------------

def build_kicad_pro(project_name: str, root_uuid: str, extra_netclasses: list[dict] | None = None) -> str:
    """Generate a KiCad 8 .kicad_pro JSON document with 2-layer JLCPCB rules."""
    classes = [
        {
            "bus_width": 12,
            "clearance": 0.2,
            "diff_pair_gap": 0.25,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2,
            "line_style": 0,
            "microvia_diameter": 0.5,
            "microvia_drill": 0.1,
            "name": "Default",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647,
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.4,
            "via_diameter": 0.8,
            "via_drill": 0.4,
            "wire_width": 6,
        },
        {
            "bus_width": 12,
            "clearance": 0.25,
            "diff_pair_gap": 0.25,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2,
            "line_style": 0,
            "microvia_diameter": 0.5,
            "microvia_drill": 0.1,
            "name": "Power",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 0,
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 1.0,
            "via_diameter": 0.9,
            "via_drill": 0.5,
            "wire_width": 6,
        },
    ]
    if extra_netclasses:
        classes.extend(extra_netclasses)

    pro = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {
                    "apply_defaults_to_fp_fields": False,
                    "apply_defaults_to_fp_shapes": False,
                    "apply_defaults_to_fp_text": False,
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.4,
                    "copper_text_italic": False,
                    "copper_text_size_h": 1.5,
                    "copper_text_size_v": 1.5,
                    "copper_text_thickness": 0.3,
                    "copper_text_upright": False,
                    "courtyard_line_width": 0.05,
                    "fab_line_width": 0.1,
                    "fab_text_italic": False,
                    "fab_text_size_h": 1.0,
                    "fab_text_size_v": 1.0,
                    "fab_text_thickness": 0.15,
                    "fab_text_upright": False,
                    "other_line_width": 0.1,
                    "other_text_italic": False,
                    "other_text_size_h": 1.0,
                    "other_text_size_v": 1.0,
                    "other_text_thickness": 0.15,
                    "other_text_upright": False,
                    "pads": {"drill": 0.9, "height": 1.7, "width": 1.7},
                    "silk_line_width": 0.12,
                    "silk_text_italic": False,
                    "silk_text_size_h": 1.0,
                    "silk_text_size_v": 1.0,
                    "silk_text_thickness": 0.15,
                    "silk_text_upright": False,
                    "zones": {"45_degree_only": True, "min_clearance": 0.3},
                },
                "diff_pair_dimensions": [{"gap": 0.0, "via_gap": 0.0, "width": 0.0}],
                "drc_exclusions": [],
                "meta": {"version": 2},
                "rule_severities": {
                    "annular_width": "error",
                    "clearance": "error",
                    "connection_width": "warning",
                    "copper_edge_clearance": "error",
                    "copper_sliver": "warning",
                    "courtyards_overlap": "error",
                    "creepage": "error",
                    "drill_out_of_range": "error",
                    "duplicate_footprints": "warning",
                    "extra_footprint": "warning",
                    "footprint": "error",
                    "footprint_filters_mismatch": "ignore",
                    "footprint_symbol_mismatch": "warning",
                    "footprint_type_mismatch": "error",
                    "hole_clearance": "error",
                    "hole_near_hole": "error",
                    "hole_to_hole": "error",
                    "holes_co_located": "warning",
                    "invalid_outline": "error",
                    "isolated_copper": "warning",
                    "item_on_disabled_layer": "error",
                    "items_not_allowed": "error",
                    "lib_footprint_issues": "warning",
                    "lib_footprint_mismatch": "ignore",
                    "malformed_courtyard": "error",
                    "mirrored_text_on_front_layer": "warning",
                    "missing_courtyard": "ignore",
                    "missing_footprint": "warning",
                    "net_conflict": "warning",
                    "nonmirrored_text_on_back_layer": "warning",
                    "npth_inside_courtyard": "ignore",
                    "padstack": "error",
                    "pth_inside_courtyard": "ignore",
                    "shorting_items": "error",
                    "silk_edge_clearance": "warning",
                    "silk_over_copper": "error",
                    "silk_overlap": "error",
                    "solder_mask_bridge": "error",
                    "starved_thermal": "error",
                    "text_height": "warning",
                    "text_thickness": "warning",
                    "through_hole_pad_without_hole": "error",
                    "track_angle": "ignore",
                    "track_dangling": "warning",
                    "track_width": "error",
                    "tracks_crossing": "error",
                    "unconnected_items": "error",
                    "unresolved_variable": "error",
                    "via_dangling": "warning",
                    "zone_has_empty_net": "error",
                    "zones_intersect": "error",
                },
                "rules": {
                    "allow_blind_buried_vias": False,
                    "allow_microvias": False,
                    "max_error": 0.005,
                    "min_clearance": 0.2,
                    "min_connection": 0.0,
                    "min_copper_edge_clearance": 0.5,
                    "min_groove_width": 0.0,
                    "min_hole_clearance": 0.25,
                    "min_hole_to_hole": 0.25,
                    "min_microvia_diameter": 0.2,
                    "min_microvia_drill": 0.1,
                    "min_resolved_spokes": 2,
                    "min_silk_clearance": 0.15,
                    "min_text_height": 0.8,
                    "min_text_thickness": 0.15,
                    "min_through_hole_diameter": 0.3,
                    "min_track_width": 0.2,
                    "min_via_annular_width": 0.15,
                    "min_via_diameter": 0.6,
                    "solder_mask_to_copper_clearance": 0.0,
                    "use_height_for_length_calcs": True,
                },
                "track_widths": [0.0, 0.4, 0.8, 1.0, 1.2],
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.8, "drill": 0.4}],
                "zones_allow_external_fillets": False,
                "zones_use_no_outline": True,
            },
            "layer_pairs": [],
            "layer_presets": [],
            "viewports": [],
        },
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "erc": {
            "erc_exclusions": [],
            "meta": {"version": 0},
            "pin_map": [
                [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
                [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2],
                [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
                [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
                [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2],
                [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2],
                [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
                [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2],
                [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
            ],
            "rule_severities": {
                "bus_definition_conflict": "error",
                "bus_entry_needed": "error",
                "bus_to_bus_conflict": "error",
                "bus_to_net_conflict": "error",
                "conflicting_netclasses": "error",
                "different_unit_footprint": "error",
                "different_unit_net": "error",
                "duplicate_reference": "error",
                "duplicate_sheet_names": "error",
                "endpoint_off_grid": "warning",
                "extra_units": "error",
                "footprint_filter": "ignore",
                "footprint_link_issues": "ignore",
                "four_way_junction": "ignore",
                "global_label_dangling": "warning",
                "hier_label_mismatch": "error",
                "label_dangling": "error",
                "label_multiple_wires": "warning",
                "lib_symbol_issues": "ignore",
                "lib_symbol_mismatch": "ignore",
                "missing_bidi_pin": "warning",
                "missing_input_pin": "warning",
                "missing_power_pin": "error",
                "missing_unit": "warning",
                "multiple_net_names": "warning",
                "net_not_bus_member": "warning",
                "no_connect_connected": "warning",
                "no_connect_dangling": "warning",
                "pin_not_connected": "error",
                "pin_not_driven": "error",
                "pin_to_pin": "warning",
                "power_pin_not_driven": "error",
                "same_local_global_label": "warning",
                "similar_label_and_power": "warning",
                "similar_labels": "warning",
                "similar_power": "warning",
                "simulation_model_issue": "error",
                "single_global_label": "ignore",
                "unannotated": "error",
                "unconnected_wire_endpoint": "warning",
                "unit_value_mismatch": "error",
                "unresolved_variable": "error",
                "wire_dangling": "error",
            },
        },
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": f"{project_name}.kicad_pro", "version": 1},
        "net_settings": {
            "classes": classes,
            "meta": {"version": 4},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [],
        },
        "pcbnew": {"page_layout_descr_file": ""},
        "schematic": {"page_layout_descr_file": ""},
        "sheets": [[root_uuid, "Root"]],
        "text_variables": {},
    }
    return json.dumps(pro, indent=2) + "\n"


# ---------------------------------------------------------------------------
# .kicad_sch (Embedded Lib Symbols + Schematic Builder)
# ---------------------------------------------------------------------------

def _sch_prop(name: str, val: str, x: float, y: float, angle: float = 0, hide: bool = False, size: float = 1.27, justify: str = "") -> str:
    hide_str = "\n\t\t\t\t(hide yes)" if hide else ""
    just_str = f"\n\t\t\t\t(justify {justify})" if justify else ""
    return (
        f'\t\t(property "{name}" "{val}"\n'
        f"\t\t\t(at {fmt(x)} {fmt(y)} {fmt(angle)})\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size {fmt(size)} {fmt(size)})\n"
        f"\t\t\t\t){just_str}{hide_str}\n"
        f"\t\t\t)\n"
        f"\t\t)"
    )


def _sch_pin(etype: str, x: float, y: float, angle: float, length: float, name: str, num: str) -> str:
    return (
        f"\t\t\t(pin {etype} line\n"
        f"\t\t\t\t(at {fmt(x)} {fmt(y)} {fmt(angle)})\n"
        f"\t\t\t\t(length {fmt(length)})\n"
        f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
        f'\t\t\t\t(number "{num}" (effects (font (size 1.27 1.27))))\n'
        f"\t\t\t)"
    )


def _sch_rect(x1: float, y1: float, x2: float, y2: float, width: float = 0.254, fill: str = "none") -> str:
    return (
        f"\t\t\t(rectangle\n"
        f"\t\t\t\t(start {fmt(x1)} {fmt(y1)})\n"
        f"\t\t\t\t(end {fmt(x2)} {fmt(y2)})\n"
        f"\t\t\t\t(stroke (width {fmt(width)}) (type default))\n"
        f"\t\t\t\t(fill (type {fill}))\n"
        f"\t\t\t)"
    )


def _sch_poly(pts: list[tuple[float, float]], width: float = 0.254, fill: str = "none") -> str:
    pts_str = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in pts)
    return (
        f"\t\t\t(polyline\n"
        f"\t\t\t\t(pts {pts_str})\n"
        f"\t\t\t\t(stroke (width {fmt(width)}) (type default))\n"
        f"\t\t\t\t(fill (type {fill}))\n"
        f"\t\t\t)"
    )


@dataclass
class LibSymbolDef:
    lib_id: str
    sexpr: str
    pins: dict[str, tuple[float, float]]  # pin number -> (x, y) in lib coords (+Y up)
    is_power: bool = False
    default_ref: str = "U"


def _make_lib_symbols() -> dict[str, LibSymbolDef]:
    """Return all embedded KiCad schematic symbol definitions."""
    defs: dict[str, LibSymbolDef] = {}

    # 1. Device:R (vertical: pin 1 top (0, 3.81), pin 2 bottom (0, -3.81))
    defs["Device:R"] = LibSymbolDef(
        lib_id="Device:R",
        default_ref="R",
        pins={"1": (0.0, 3.81), "2": (0.0, -3.81)},
        sexpr="\n".join([
            '\t(symbol "Device:R"',
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 0))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "R", 2.032, 0, 90),
            _sch_prop("Value", "R", 0, 0, 90),
            _sch_prop("Footprint", "", -1.778, 0, 90, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "R_0_1"',
            _sch_rect(-1.016, -2.54, 1.016, 2.54, 0.254, "none"),
            "\t\t)",
            '\t\t(symbol "R_1_1"',
            _sch_pin("passive", 0, 3.81, 270, 1.27, "~", "1"),
            _sch_pin("passive", 0, -3.81, 90, 1.27, "~", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 2. Device:C (non-polarized capacitor, vertical)
    defs["Device:C"] = LibSymbolDef(
        lib_id="Device:C",
        default_ref="C",
        pins={"1": (0.0, 3.81), "2": (0.0, -3.81)},
        sexpr="\n".join([
            '\t(symbol "Device:C"',
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 0.254))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "C", 0.635, 2.54, 0, justify="left"),
            _sch_prop("Value", "C", 0.635, -2.54, 0, justify="left"),
            _sch_prop("Footprint", "", 0.9652, 3.81, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "C_0_1"',
            _sch_poly([(-2.032, -0.762), (2.032, -0.762)], 0.508),
            _sch_poly([(-2.032, 0.762), (2.032, 0.762)], 0.508),
            "\t\t)",
            '\t\t(symbol "C_1_1"',
            _sch_pin("passive", 0, 3.81, 270, 2.794, "~", "1"),
            _sch_pin("passive", 0, -3.81, 90, 2.794, "~", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 3. Device:C_Polarized (1 = + top, 2 = - bottom)
    defs["Device:C_Polarized"] = LibSymbolDef(
        lib_id="Device:C_Polarized",
        default_ref="C",
        pins={"1": (0.0, 3.81), "2": (0.0, -3.81)},
        sexpr="\n".join([
            '\t(symbol "Device:C_Polarized"',
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 0.254))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "C", 0.635, 2.54, 0, justify="left"),
            _sch_prop("Value", "C_Polarized", 0.635, -2.54, 0, justify="left"),
            _sch_prop("Footprint", "", 0.9652, 3.81, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "C_Polarized_0_1"',
            _sch_rect(-2.286, 0.508, 2.286, 1.016, 0.254, "none"),
            _sch_poly([(-1.778, 2.286), (-0.762, 2.286)], 0.1524),
            _sch_poly([(-1.27, 2.794), (-1.27, 1.778)], 0.1524),
            _sch_poly([(-2.286, -0.762), (2.286, -0.762)], 0.508),
            "\t\t)",
            '\t\t(symbol "C_Polarized_1_1"',
            _sch_pin("passive", 0, 3.81, 270, 2.794, "~", "1"),
            _sch_pin("passive", 0, -3.81, 90, 2.794, "~", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 4. Device:D (horizontal: 1=K left (-3.81, 0), 2=A right (3.81, 0))
    defs["Device:D"] = LibSymbolDef(
        lib_id="Device:D",
        default_ref="D",
        pins={"1": (-3.81, 0.0), "2": (3.81, 0.0)},
        sexpr="\n".join([
            '\t(symbol "Device:D"',
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 1.016) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "D", 0, 2.54, 0),
            _sch_prop("Value", "D", 0, -2.54, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "D_0_1"',
            _sch_poly([(-1.27, 1.27), (-1.27, -1.27)], 0.254),
            _sch_poly([(1.27, 0), (-1.27, 0)], 0.254),
            _sch_poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0), (1.27, 1.27)], 0.254, "outline"),
            "\t\t)",
            '\t\t(symbol "D_1_1"',
            _sch_pin("passive", -3.81, 0, 0, 2.54, "K", "1"),
            _sch_pin("passive", 3.81, 0, 180, 2.54, "A", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 5. Device:LED (1=K left (-3.81, 0), 2=A right (3.81, 0))
    defs["Device:LED"] = LibSymbolDef(
        lib_id="Device:LED",
        default_ref="D",
        pins={"1": (-3.81, 0.0), "2": (3.81, 0.0)},
        sexpr="\n".join([
            '\t(symbol "Device:LED"',
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 1.016) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "D", 0, 2.54, 0),
            _sch_prop("Value", "LED", 0, -2.54, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "LED_0_1"',
            _sch_poly([(-1.27, 1.27), (-1.27, -1.27)], 0.254),
            _sch_poly([(1.27, 0), (-1.27, 0)], 0.254),
            _sch_poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0), (1.27, 1.27)], 0.254, "none"),
            _sch_poly([(-1.524, 2.794), (-3.048, 4.318)], 0.1524),
            _sch_poly([(-0.508, 2.794), (-2.032, 4.318)], 0.1524),
            "\t\t)",
            '\t\t(symbol "LED_1_1"',
            _sch_pin("passive", -3.81, 0, 0, 2.54, "K", "1"),
            _sch_pin("passive", 3.81, 0, 180, 2.54, "A", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 6. Device:Q_NMOS_GDS (1=G (-5.08, 0), 2=D (2.54, 5.08), 3=S (2.54, -5.08))
    defs["Device:Q_NMOS_GDS"] = LibSymbolDef(
        lib_id="Device:Q_NMOS_GDS",
        default_ref="Q",
        pins={"1": (-5.08, 0.0), "2": (2.54, 5.08), "3": (2.54, -5.08)},
        sexpr="\n".join([
            '\t(symbol "Device:Q_NMOS_GDS"',
            "\t\t(pin_names (offset 0) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "Q", 5.08, 1.905, 0, justify="left"),
            _sch_prop("Value", "Q_NMOS_GDS", 5.08, 0, 0, justify="left"),
            _sch_prop("Footprint", "", 5.08, -1.905, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "Q_NMOS_GDS_0_1"',
            "\t\t\t(circle (center 0.762 0) (radius 3.302) (stroke (width 0.254) (type default)) (fill (type none)))",
            _sch_poly([(-2.54, 0), (-0.762, 0), (-0.762, -2.54)], 0.254),
            _sch_poly([(0, 2.032), (0, 0.762)], 0.254),
            _sch_poly([(0, 0.635), (0, -0.635)], 0.254),
            _sch_poly([(0, -0.762), (0, -2.032)], 0.254),
            _sch_poly([(0, 1.524), (2.54, 1.524), (2.54, 2.54)], 0.254),
            _sch_poly([(0, 0), (2.54, 0), (2.54, -2.54)], 0.254),
            _sch_poly([(0, -1.524), (2.54, -1.524)], 0.254),
            _sch_poly([(0.381, 0), (1.397, 0.508), (1.397, -0.508), (0.381, 0)], 0.254, "outline"),
            "\t\t)",
            '\t\t(symbol "Q_NMOS_GDS_1_1"',
            _sch_pin("input", -5.08, 0, 0, 2.54, "G", "1"),
            _sch_pin("passive", 2.54, 5.08, 270, 2.54, "D", "2"),
            _sch_pin("passive", 2.54, -5.08, 90, 2.54, "S", "3"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 7. Diode_Bridge:W10M (1=+ right (7.62,0), 2=~ bottom (0,-7.62), 3=- left (-7.62,0), 4=~ top (0,7.62))
    defs["Diode_Bridge:W10M"] = LibSymbolDef(
        lib_id="Diode_Bridge:W10M",
        default_ref="BR",
        pins={"1": (7.62, 0.0), "2": (0.0, -7.62), "3": (-7.62, 0.0), "4": (0.0, 7.62)},
        sexpr="\n".join([
            '\t(symbol "Diode_Bridge:W10M"',
            "\t\t(pin_names (offset 0))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "BR", 2.54, 6.985, 0, justify="left"),
            _sch_prop("Value", "W10M", 2.54, 5.08, 0, justify="left"),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "W10M_0_1"',
            _sch_poly([(0, 5.08), (5.08, 0), (0, -5.08), (-5.08, 0), (0, 5.08)], 0.254, "background"),
            _sch_poly([(-3.556, 0.635), (-2.032, 0.635)], 0.1524),
            _sch_poly([(2.54, 0.635), (3.556, 0.635)], 0.1524),
            _sch_poly([(3.048, 1.143), (3.048, 0.127)], 0.1524),
            "\t\t)",
            '\t\t(symbol "W10M_1_1"',
            _sch_pin("passive", 7.62, 0, 180, 2.54, "+", "1"),
            _sch_pin("passive", 0, -7.62, 90, 2.54, "~", "2"),
            _sch_pin("passive", -7.62, 0, 0, 2.54, "-", "3"),
            _sch_pin("passive", 0, 7.62, 270, 2.54, "~", "4"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 8. Isolator:PC817 (1=A (-6.35, 2.54), 2=K (-6.35, -2.54), 3=E (6.35, -2.54), 4=C (6.35, 2.54))
    defs["Isolator:PC817"] = LibSymbolDef(
        lib_id="Isolator:PC817",
        default_ref="U",
        pins={"1": (-6.35, 2.54), "2": (-6.35, -2.54), "3": (6.35, -2.54), "4": (6.35, 2.54)},
        sexpr="\n".join([
            '\t(symbol "Isolator:PC817"',
            "\t\t(pin_names (offset 0.508) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "U", 0, 5.08, 0),
            _sch_prop("Value", "PC817", 0, -5.08, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "PC817_0_1"',
            _sch_rect(-3.81, -3.81, 3.81, 3.81, 0.254, "background"),
            _sch_poly([(-2.54, 2.54), (-2.54, -2.54)], 0.2032),
            _sch_poly([(-3.175, 1.27), (-1.905, 1.27), (-2.54, -0.508), (-3.175, 1.27)], 0.2032, "outline"),
            _sch_poly([(-3.175, -0.508), (-1.905, -0.508)], 0.2032),
            _sch_poly([(1.524, 1.524), (1.524, -1.524)], 0.254),
            _sch_poly([(3.81, 2.54), (2.794, 2.54), (1.524, 0.762)], 0.2032),
            _sch_poly([(1.524, -0.762), (2.794, -2.54), (3.81, -2.54)], 0.2032),
            "\t\t)",
            '\t\t(symbol "PC817_1_1"',
            _sch_pin("passive", -6.35, 2.54, 0, 2.54, "A", "1"),
            _sch_pin("passive", -6.35, -2.54, 0, 2.54, "K", "2"),
            _sch_pin("passive", 6.35, -2.54, 180, 2.54, "E", "3"),
            _sch_pin("passive", 6.35, 2.54, 180, 2.54, "C", "4"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 9. Connector_Generic:Conn_01x02 (1: (-5.08, 0), 2: (-5.08, -2.54))
    defs["Connector_Generic:Conn_01x02"] = LibSymbolDef(
        lib_id="Connector_Generic:Conn_01x02",
        default_ref="J",
        pins={"1": (-5.08, 0.0), "2": (-5.08, -2.54)},
        sexpr="\n".join([
            '\t(symbol "Connector_Generic:Conn_01x02"',
            "\t\t(pin_names (offset 1.016) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "J", 0, 2.54, 0),
            _sch_prop("Value", "Conn_01x02", 0, -5.08, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "Conn_01x02_1_1"',
            _sch_rect(-2.54, -3.81, 2.54, 1.27, 0.254, "background"),
            _sch_pin("passive", -5.08, 0, 0, 2.54, "Pin_1", "1"),
            _sch_pin("passive", -5.08, -2.54, 0, 2.54, "Pin_2", "2"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 10. Connector_Generic:Conn_01x03 (1: (-5.08, 2.54), 2: (-5.08, 0), 3: (-5.08, -2.54))
    defs["Connector_Generic:Conn_01x03"] = LibSymbolDef(
        lib_id="Connector_Generic:Conn_01x03",
        default_ref="J",
        pins={"1": (-5.08, 2.54), "2": (-5.08, 0.0), "3": (-5.08, -2.54)},
        sexpr="\n".join([
            '\t(symbol "Connector_Generic:Conn_01x03"',
            "\t\t(pin_names (offset 1.016) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "J", 0, 5.08, 0),
            _sch_prop("Value", "Conn_01x03", 0, -5.08, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "Conn_01x03_1_1"',
            _sch_rect(-2.54, -3.81, 2.54, 3.81, 0.254, "background"),
            _sch_pin("passive", -5.08, 2.54, 0, 2.54, "Pin_1", "1"),
            _sch_pin("passive", -5.08, 0, 0, 2.54, "Pin_2", "2"),
            _sch_pin("passive", -5.08, -2.54, 0, 2.54, "Pin_3", "3"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 11. Regulator_Switching:Pololu_U3V16F12 (1=VOUT (8.89, 2.54), 2=GND (0, -7.62), 3=VIN (-8.89, 2.54))
    defs["Regulator_Switching:Pololu_U3V16F12"] = LibSymbolDef(
        lib_id="Regulator_Switching:Pololu_U3V16F12",
        default_ref="U",
        pins={"1": (8.89, 2.54), "2": (0.0, -7.62), "3": (-8.89, 2.54)},
        sexpr="\n".join([
            '\t(symbol "Regulator_Switching:Pololu_U3V16F12"',
            "\t\t(pin_names (offset 1.016))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "U", 0, 6.35, 0),
            _sch_prop("Value", "Pololu_U3V16F12", 0, -10.16, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "Pololu_U3V16F12_0_1"',
            _sch_rect(-6.35, -5.08, 6.35, 5.08, 0.254, "background"),
            "\t\t)",
            '\t\t(symbol "Pololu_U3V16F12_1_1"',
            _sch_pin("power_out", 8.89, 2.54, 180, 2.54, "VOUT", "1"),
            _sch_pin("power_in", 0, -7.62, 90, 2.54, "GND", "2"),
            _sch_pin("power_in", -8.89, 2.54, 0, 2.54, "VIN", "3"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 12. MCU_Module:RPi_Pico_W (40-pin DIP)
    pico_pin_defs = [
        ("1", "GP0", "bidirectional"), ("2", "GP1", "bidirectional"), ("3", "GND", "power_in"),
        ("4", "GP2", "bidirectional"), ("5", "GP3", "bidirectional"), ("6", "GP4", "bidirectional"),
        ("7", "GP5", "bidirectional"), ("8", "GND", "power_in"), ("9", "GP6", "bidirectional"),
        ("10", "GP7", "bidirectional"), ("11", "GP8", "bidirectional"), ("12", "GP9", "bidirectional"),
        ("13", "GND", "power_in"), ("14", "GP10", "bidirectional"), ("15", "GP11", "bidirectional"),
        ("16", "GP12", "bidirectional"), ("17", "GP13", "bidirectional"), ("18", "GND", "power_in"),
        ("19", "GP14", "bidirectional"), ("20", "GP15", "bidirectional"),
        ("21", "GP16", "bidirectional"), ("22", "GP17", "bidirectional"), ("23", "GND", "power_in"),
        ("24", "GP18", "bidirectional"), ("25", "GP19", "bidirectional"), ("26", "GP20", "bidirectional"),
        ("27", "GP21", "bidirectional"), ("28", "GND", "power_in"), ("29", "GP22", "bidirectional"),
        ("30", "RUN", "input"), ("31", "GP26", "bidirectional"), ("32", "GP27", "bidirectional"),
        ("33", "AGND", "power_in"), ("34", "GP28", "bidirectional"), ("35", "ADC_VREF", "passive"),
        ("36", "3V3", "power_out"), ("37", "3V3_EN", "input"), ("38", "GND", "power_in"),
        ("39", "VSYS", "passive"), ("40", "VBUS", "passive"),
    ]
    pico_pins_coord: dict[str, tuple[float, float]] = {}
    pico_pin_lines: list[str] = []
    for i in range(20):
        num, name, etype = pico_pin_defs[i]
        py = round(24.13 - i * 2.54, 4)
        pico_pins_coord[num] = (-15.24, py)
        pico_pin_lines.append(_sch_pin(etype, -15.24, py, 0, 2.54, name, num))
    for i in range(20):
        idx = 39 - i  # pin 40 at top, pin 21 at bottom
        num, name, etype = pico_pin_defs[idx]
        py = round(24.13 - i * 2.54, 4)
        pico_pins_coord[num] = (15.24, py)
        pico_pin_lines.append(_sch_pin(etype, 15.24, py, 180, 2.54, name, num))

    defs["MCU_Module:RPi_Pico_W"] = LibSymbolDef(
        lib_id="MCU_Module:RPi_Pico_W",
        default_ref="U",
        pins=pico_pins_coord,
        sexpr="\n".join([
            '\t(symbol "MCU_Module:RPi_Pico_W"',
            "\t\t(pin_names (offset 1.016))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "U", 0, 27.94, 0),
            _sch_prop("Value", "RPi_Pico_W", 0, -27.94, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "~", 0, 0, 0, hide=True),
            '\t\t(symbol "RPi_Pico_W_0_1"',
            _sch_rect(-12.7, -26.67, 12.7, 26.67, 0.254, "background"),
            "\t\t)",
            '\t\t(symbol "RPi_Pico_W_1_1"',
            *pico_pin_lines,
            "\t\t)",
            "\t)",
        ]),
    )

    # 13. power:GND
    defs["power:GND"] = LibSymbolDef(
        lib_id="power:GND",
        default_ref="#PWR",
        is_power=True,
        pins={"1": (0.0, 0.0)},
        sexpr="\n".join([
            '\t(symbol "power:GND"',
            "\t\t(power)",
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 0) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "#PWR", 0, -6.35, 0, hide=True),
            _sch_prop("Value", "GND", 0, -3.81, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "", 0, 0, 0, hide=True),
            '\t\t(symbol "GND_0_1"',
            _sch_poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)], 0),
            "\t\t)",
            '\t\t(symbol "GND_1_1"',
            _sch_pin("power_in", 0, 0, 270, 0, "GND", "1"),
            "\t\t)",
            "\t)",
        ]),
    )

    # 14. power:PWR_FLAG
    defs["power:PWR_FLAG"] = LibSymbolDef(
        lib_id="power:PWR_FLAG",
        default_ref="#FLG",
        is_power=True,
        pins={"1": (0.0, 0.0)},
        sexpr="\n".join([
            '\t(symbol "power:PWR_FLAG"',
            "\t\t(power)",
            "\t\t(pin_numbers (hide yes))",
            "\t\t(pin_names (offset 0) (hide yes))",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)",
            _sch_prop("Reference", "#FLG", 0, 1.905, 0, hide=True),
            _sch_prop("Value", "PWR_FLAG", 0, 3.81, 0),
            _sch_prop("Footprint", "", 0, 0, 0, hide=True),
            _sch_prop("Datasheet", "", 0, 0, 0, hide=True),
            '\t\t(symbol "PWR_FLAG_0_0"',
            _sch_pin("power_out", 0, 0, 90, 0, "pwr", "1"),
            "\t\t)",
            '\t\t(symbol "PWR_FLAG_0_1"',
            _sch_poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)], 0),
            "\t\t)",
            "\t)",
        ]),
    )

    return defs


PICO_PIN_NAMES: dict[str, str] = {
    "1": "GP0", "2": "GP1", "3": "GND", "4": "GP2", "5": "GP3",
    "6": "GP4", "7": "GP5", "8": "GND", "9": "GP6", "10": "GP7",
    "11": "GP8", "12": "GP9", "13": "GND", "14": "GP10", "15": "GP11",
    "16": "GP12", "17": "GP13", "18": "GND", "19": "GP14", "20": "GP15",
    "21": "GP16", "22": "GP17", "23": "GND", "24": "GP18", "25": "GP19",
    "26": "GP20", "27": "GP21", "28": "GND", "29": "GP22", "30": "RUN",
    "31": "GP26", "32": "GP27", "33": "AGND", "34": "GP28", "35": "ADC_VREF",
    "36": "3V3", "37": "3V3_EN", "38": "GND", "39": "VSYS", "40": "VBUS",
}


def pico_pad_nets(ref: str, connected: dict[str, str]) -> dict[str, str]:
    """Return full 40-pin net dictionary including schematic parity unconnected-* nets."""
    out = dict(connected)
    for num, pname in PICO_PIN_NAMES.items():
        if num not in out:
            out[num] = f"unconnected-({ref}-{pname}-Pad{num})"
    return out


LIB_SYMBOLS = _make_lib_symbols()


@dataclass
class SchSymbolInstance:
    ref: str
    lib_id: str
    value: str
    footprint: str
    x: float
    y: float
    angle: float
    uuid: str
    datasheet: str = "~"
    ref_offset: tuple[float, float] = (0.0, -5.08)
    val_offset: tuple[float, float] = (0.0, 5.08)
    hide_ref: bool = False
    hide_val: bool = False


class SchematicBuilder:
    """Builds a self-contained KiCad 8 .kicad_sch file with exact pin tracking."""

    def __init__(self, project_name: str, title: str, rev: str = "1.0", paper: str = "A4") -> None:
        self.project_name = project_name
        self.title = title
        self.rev = rev
        self.paper = paper
        self.root_uuid = det_uuid(project_name, "sch_root")
        self.used_libs: list[str] = []
        self.symbols: list[SchSymbolInstance] = []
        self.sym_by_ref: dict[str, SchSymbolInstance] = {}
        self.wires: list[tuple[tuple[float, float], tuple[float, float], str]] = []
        self.labels: list[tuple[str, float, float, float, str, str]] = []
        self.texts: list[tuple[str, float, float, float, str]] = []
        self.junctions: list[tuple[float, float, str]] = []
        self.no_connects: list[tuple[float, float, str]] = []
        self._pwr_idx = 0
        self._flg_idx = 0

    def add_symbol(
        self,
        ref: str,
        lib_id: str,
        value: str,
        footprint: str,
        x: float,
        y: float,
        angle: float = 0.0,
        datasheet: str = "~",
        ref_offset: tuple[float, float] = (0.0, -5.08),
        val_offset: tuple[float, float] = (0.0, 5.08),
        hide_ref: bool = False,
        hide_val: bool = False,
    ) -> SchSymbolInstance:
        if lib_id not in self.used_libs:
            self.used_libs.append(lib_id)
        inst = SchSymbolInstance(
            ref=ref,
            lib_id=lib_id,
            value=value,
            footprint=footprint,
            x=x,
            y=y,
            angle=angle,
            uuid=det_uuid(self.project_name, f"sym:{ref}"),
            datasheet=datasheet,
            ref_offset=ref_offset,
            val_offset=val_offset,
            hide_ref=hide_ref,
            hide_val=hide_val,
        )
        self.symbols.append(inst)
        self.sym_by_ref[ref] = inst
        return inst

    def add_gnd(self, x: float, y: float, angle: float = 0.0) -> SchSymbolInstance:
        self._pwr_idx += 1
        return self.add_symbol(
            ref=f"#PWR{self._pwr_idx:03d}",
            lib_id="power:GND",
            value="GND",
            footprint="",
            x=x,
            y=y,
            angle=angle,
            ref_offset=(0, 6.35),
            val_offset=(0, 3.81),
            hide_ref=True,
        )

    def add_pwr_flag(self, x: float, y: float, angle: float = 0.0) -> SchSymbolInstance:
        self._flg_idx += 1
        return self.add_symbol(
            ref=f"#FLG{self._flg_idx:03d}",
            lib_id="power:PWR_FLAG",
            value="PWR_FLAG",
            footprint="",
            x=x,
            y=y,
            angle=angle,
            ref_offset=(0, -1.905),
            val_offset=(0, -3.81),
            hide_ref=True,
        )

    def pin_pos(self, ref: str, pin_num: str) -> tuple[float, float]:
        """Return exact (x, y) sheet coordinates of pin_num on placed symbol ref."""
        inst = self.sym_by_ref[ref]
        px, py = LIB_SYMBOLS[inst.lib_id].pins[pin_num]
        rx, ry = rotate_pt(px, py, inst.angle)
        return (round(inst.x + rx, 4), round(inst.y - ry, 4))

    def wire(self, p1: tuple[float, float], p2: tuple[float, float]) -> None:
        if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) < 1e-6:
            return
        uid = det_uuid(self.project_name, f"wire:{len(self.wires)}:{p1}:{p2}")
        self.wires.append((p1, p2, uid))

    def wire_ortho(self, p1: tuple[float, float], p2: tuple[float, float], horiz_first: bool = True) -> None:
        """Connect p1 to p2 with a 1- or 2-segment orthogonal wire."""
        if abs(p1[0] - p2[0]) < 1e-6 or abs(p1[1] - p2[1]) < 1e-6:
            self.wire(p1, p2)
            return
        mid = (p2[0], p1[1]) if horiz_first else (p1[0], p2[1])
        self.wire(p1, mid)
        self.wire(mid, p2)

    def label(self, name: str, pos: tuple[float, float], angle: float = 0.0, justify: str = "left bottom") -> None:
        uid = det_uuid(self.project_name, f"label:{len(self.labels)}:{name}:{pos}")
        self.labels.append((name, pos[0], pos[1], angle, justify, uid))

    def text(self, msg: str, x: float, y: float, size: float = 1.5, justify: str = "left") -> None:
        uid = det_uuid(self.project_name, f"schtext:{len(self.texts)}:{x}:{y}")
        self.texts.append((msg, x, y, size, justify))

    def junction(self, pos: tuple[float, float]) -> None:
        uid = det_uuid(self.project_name, f"junc:{len(self.junctions)}:{pos}")
        self.junctions.append((pos[0], pos[1], uid))

    def no_connect(self, pos: tuple[float, float]) -> None:
        uid = det_uuid(self.project_name, f"nc:{len(self.no_connects)}:{pos}")
        self.no_connects.append((pos[0], pos[1], uid))

    def build(self) -> str:
        lines: list[str] = [
            "(kicad_sch",
            "\t(version 20231120)",
            '\t(generator "eeschema")',
            '\t(generator_version "8.0")',
            f'\t(uuid "{self.root_uuid}")',
            f'\t(paper "{self.paper}")',
            "\t(title_block",
            f'\t\t(title "{self.title}")',
            f'\t\t(rev "{self.rev}")',
            "\t)",
            "\t(lib_symbols",
        ]
        for lib_id in self.used_libs:
            lines.append(LIB_SYMBOLS[lib_id].sexpr)
        lines.append("\t)")

        for x, y, uid in self.junctions:
            lines.append(f'\t(junction (at {fmt(x)} {fmt(y)}) (diameter 0) (color 0 0 0 0) (uuid "{uid}"))')

        for x, y, uid in self.no_connects:
            lines.append(f'\t(no_connect (at {fmt(x)} {fmt(y)}) (uuid "{uid}"))')

        for p1, p2, uid in self.wires:
            lines.append(
                f"\t(wire (pts (xy {fmt(p1[0])} {fmt(p1[1])}) (xy {fmt(p2[0])} {fmt(p2[1])})) "
                f'(stroke (width 0) (type default)) (uuid "{uid}"))'
            )

        for name, lx, ly, angle, justify, uid in self.labels:
            lines.append(
                f'\t(label "{name}" (at {fmt(lx)} {fmt(ly)} {fmt(angle)}) '
                f"(fields_autoplaced yes) "
                f"(effects (font (size 1.27 1.27)) (justify {justify})) "
                f'(uuid "{uid}"))'
            )

        for msg, tx, ty, size, justify in self.texts:
            uid = det_uuid(self.project_name, f"txt:{tx}:{ty}:{msg}")
            lines.append(
                f'\t(text "{msg}" (exclude_from_sim no) (at {fmt(tx)} {fmt(ty)} 0) '
                f"(effects (font (size {fmt(size)} {fmt(size)})) (justify {justify})) "
                f'(uuid "{uid}"))'
            )

        for inst in self.symbols:
            lib = LIB_SYMBOLS[inst.lib_id]
            in_bom = "yes"
            on_board = "yes"
            lines.extend([
                "\t(symbol",
                f'\t\t(lib_id "{inst.lib_id}")',
                f"\t\t(at {fmt(inst.x)} {fmt(inst.y)} {fmt(inst.angle)})",
                "\t\t(unit 1)",
                "\t\t(exclude_from_sim no)",
                f"\t\t(in_bom {in_bom})",
                f"\t\t(on_board {on_board})",
                "\t\t(dnp no)",
                f'\t\t(uuid "{inst.uuid}")',
                _sch_prop("Reference", inst.ref, inst.x + inst.ref_offset[0], inst.y + inst.ref_offset[1], 0, hide=inst.hide_ref),
                _sch_prop("Value", inst.value, inst.x + inst.val_offset[0], inst.y + inst.val_offset[1], 0, hide=inst.hide_val),
                _sch_prop("Footprint", inst.footprint, inst.x, inst.y, 0, hide=True),
                _sch_prop("Datasheet", inst.datasheet, inst.x, inst.y, 0, hide=True),
            ])
            for pin_num in lib.pins:
                puid = det_uuid(self.project_name, f"pin:{inst.ref}:{pin_num}")
                lines.append(f'\t\t(pin "{pin_num}" (uuid "{puid}"))')
            lines.extend([
                "\t\t(instances",
                f'\t\t\t(project "{self.project_name}"',
                f'\t\t\t\t(path "/{self.root_uuid}"',
                f'\t\t\t\t\t(reference "{inst.ref}")',
                "\t\t\t\t\t(unit 1)",
                "\t\t\t\t)",
                "\t\t\t)",
                "\t\t)",
                "\t)",
            ])

        lines.extend([
            "\t(sheet_instances",
            '\t\t(path "/"',
            '\t\t\t(page "1")',
            "\t\t)",
            "\t)",
            ")",
        ])
        return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# .kicad_pcb (Footprints, Routing, Zones & Self-Checker)
# ---------------------------------------------------------------------------

@dataclass
class PadDef:
    num: str
    pad_type: str  # "thru_hole" or "np_thru_hole"
    shape: str     # "circle", "rect", "oval", "roundrect"
    lx: float
    ly: float
    w: float
    h: float
    drill: float


@dataclass
class FootprintShape:
    kind: str  # "line", "rect", "circle"
    layer: str
    p1: tuple[float, float]
    p2: tuple[float, float]
    width: float = 0.12
    fill: str = "no"


@dataclass
class FootprintText:
    text: str
    layer: str
    lx: float
    ly: float
    angle: float = 0.0
    size: float = 1.0
    thickness: float = 0.15


@dataclass
class FootprintDef:
    name: str
    descr: str
    pads: list[PadDef]
    shapes: list[FootprintShape]
    texts: list[FootprintText]
    crtyd: tuple[float, float, float, float]  # local (xmin, ymin, xmax, ymax)
    ref_pos: tuple[float, float]
    val_pos: tuple[float, float]
    board_only: bool = False


@dataclass
class PlacedFootprint:
    ref: str
    value: str
    fp_def: FootprintDef
    x: float
    y: float
    angle: float
    sch_uuid: str | None
    pad_nets: dict[str, str]  # pad_num -> net_name
    ref_pos_override: tuple[float, float] | None = None
    ref_world_pos: tuple[float, float] | None = None
    ref_angle: float = 0.0


@dataclass
class TrackSeg:
    net: str
    layer: str
    x1: float
    y1: float
    x2: float
    y2: float
    width: float


@dataclass
class ViaItem:
    net: str
    x: float
    y: float
    size: float
    drill: float


@dataclass
class CopperZone:
    net: str
    layer: str
    name: str
    pts: list[tuple[float, float]]
    thermal_gap: float = 0.5
    thermal_bridge: float = 0.5
    clearance: float = 0.3
    min_thickness: float = 0.25


@dataclass
class KeepoutZone:
    name: str
    layers: list[str]
    pts: list[tuple[float, float]]
    tracks: str = "not_allowed"
    vias: str = "not_allowed"
    pads: str = "not_allowed"
    copperpour: str = "not_allowed"
    footprints: str = "allowed"


# --- Reusable Footprint Factories ---

def fp_pico_w_tht() -> FootprintDef:
    """40-pin Raspberry Pi Pico W THT socket footprint (1.0 mm drill, 1.7 mm pad)."""
    pads: list[PadDef] = []
    for i in range(20):
        shape = "roundrect" if i == 0 else "circle"
        pads.append(PadDef(str(i + 1), "thru_hole", shape, 0.0, round(i * 2.54, 4), 1.7, 1.7, 1.0))
    for i in range(20):
        num = str(40 - i)
        pads.append(PadDef(num, "thru_hole", "circle", 17.78, round(i * 2.54, 4), 1.7, 1.7, 1.0))

    # Pico body: 21.0 x 51.0 mm centered between x=0 and x=17.78 -> x in [-1.61, 19.39], y in [-1.37, 49.63]
    # Keep F.SilkS outside pad mask clearance (pads at x=0, 17.78 with r=0.85, mask r=0.90)
    shapes = [
        # F.Fab full outline
        FootprintShape("rect", "F.Fab", (-1.61, -1.37), (19.39, 49.63), 0.1),
        # F.SilkS top/bottom edge bars & pin 1 notch outside pads
        FootprintShape("line", "F.SilkS", (1.2, -1.5), (16.58, -1.5), 0.12),
        FootprintShape("line", "F.SilkS", (1.2, 49.76), (16.58, 49.76), 0.12),
        FootprintShape("line", "F.SilkS", (-1.5, -1.0), (-1.5, 1.0), 0.12),
        # USB connector outline on F.Fab (top edge)
        FootprintShape("rect", "F.Fab", (4.89, -2.5), (12.89, 3.0), 0.1),
        # Courtyard
        FootprintShape("rect", "F.CrtYd", (-1.9, -2.0), (19.68, 50.2), 0.05),
    ]
    texts = [
        FootprintText("USB", "F.SilkS", 8.89, -0.4, 0.0, 1.0, 0.15),
        FootprintText("GP15", "F.SilkS", 3.4, 48.26, 0.0, 0.85, 0.15),
        FootprintText("GP16", "F.SilkS", 14.3, 48.26, 0.0, 0.85, 0.15),
        FootprintText("VSYS", "F.SilkS", 14.3, 2.54, 0.0, 0.85, 0.15),
        FootprintText("3V3", "F.SilkS", 14.8, 10.16, 0.0, 0.85, 0.15),
    ]
    return FootprintDef(
        name="RPi_Pico_W_THT",
        descr="Raspberry Pi Pico W 40-pin 2.54mm female header socket",
        pads=pads,
        shapes=shapes,
        texts=texts,
        crtyd=(-1.9, -2.0, 19.68, 50.2),
        ref_pos=(8.89, 24.0),
        val_pos=(8.89, 26.5),
    )


def fp_terminal_508_2pin() -> FootprintDef:
    """5.08mm 2-pin screw terminal (Pin 1 at (0,0), Pin 2 at (5.08,0), wire opening at +Y)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 2.6, 2.6, 1.3),
        PadDef("2", "thru_hole", "circle", 5.08, 0.0, 2.6, 2.6, 1.3),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (-2.7, -4.8), (7.78, 4.8), 0.12),
        FootprintShape("line", "F.SilkS", (-2.7, 3.6), (7.78, 3.6), 0.12),  # Wire-entry side bar (+Y)
        FootprintShape("rect", "F.Fab", (-2.54, -4.6), (7.62, 4.6), 0.1),
        FootprintShape("rect", "F.CrtYd", (-3.0, -5.1), (8.08, 5.1), 0.05),
    ]
    return FootprintDef(
        name="TerminalBlock_5.08mm_1x02",
        descr="2-pin 5.08mm screw terminal block, wire opening toward +Y",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-3.0, -5.1, 8.08, 5.1),
        ref_pos=(2.54, -6.1),
        val_pos=(2.54, 6.2),
    )


def fp_diode_do201ad() -> FootprintDef:
    """DO-201AD axial diode (1N5822): Pin 1=K at (0,0), Pin 2=A at (15.24,0), 1.6mm drill."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 3.2, 3.2, 1.6),
        PadDef("2", "thru_hole", "circle", 15.24, 0.0, 3.2, 3.2, 1.6),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (2.8, -2.7), (12.44, 2.7), 0.12),
        # Triple cathode band near Pin 1
        FootprintShape("line", "F.SilkS", (4.1, -2.7), (4.1, 2.7), 0.15),
        FootprintShape("line", "F.SilkS", (4.3, -2.7), (4.3, 2.7), 0.15),
        FootprintShape("line", "F.SilkS", (4.5, -2.7), (4.5, 2.7), 0.15),
        FootprintShape("line", "F.SilkS", (1.9, 0.0), (2.8, 0.0), 0.12),
        FootprintShape("line", "F.SilkS", (12.44, 0.0), (13.34, 0.0), 0.12),
        FootprintShape("rect", "F.Fab", (2.9, -2.5), (12.34, 2.5), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.9, -2.95), (17.14, 2.95), 0.05),
    ]
    return FootprintDef(
        name="D_DO-201AD_P15.24mm",
        descr="DO-201AD horizontal diode (1N5822), 1.6mm drill, Pin 1 = Cathode",
        pads=pads,
        shapes=shapes,
        texts=[FootprintText("K", "F.SilkS", 0.0, -2.6, 0.0, 0.85, 0.15)],
        crtyd=(-1.9, -2.95, 17.14, 2.95),
        ref_pos=(7.62, -3.9),
        val_pos=(7.62, 3.9),
    )


def fp_diode_do41() -> FootprintDef:
    """DO-41 axial diode (1N4007 / 1N5819): Pin 1=K at (0,0), Pin 2=A at (10.16,0)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.7, 1.7, 0.9),
        PadDef("2", "thru_hole", "circle", 10.16, 0.0, 1.7, 1.7, 0.9),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (2.2, -1.5), (7.96, 1.5), 0.12),
        FootprintShape("line", "F.SilkS", (3.1, -1.5), (3.1, 1.5), 0.15),
        FootprintShape("line", "F.SilkS", (3.3, -1.5), (3.3, 1.5), 0.15),
        FootprintShape("line", "F.SilkS", (1.2, 0.0), (2.2, 0.0), 0.12),
        FootprintShape("line", "F.SilkS", (7.96, 0.0), (8.96, 0.0), 0.12),
        FootprintShape("rect", "F.Fab", (2.3, -1.4), (7.86, 1.4), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.3, -1.8), (11.46, 1.8), 0.05),
    ]
    return FootprintDef(
        name="D_DO-41_P10.16mm",
        descr="DO-41 horizontal diode, 0.9mm drill, Pin 1 = Cathode",
        pads=pads,
        shapes=shapes,
        texts=[FootprintText("K", "F.SilkS", 1.6, -2.0, 0.0, 0.85, 0.15)],
        crtyd=(-1.3, -1.8, 11.46, 1.8),
        ref_pos=(5.08, -2.7),
        val_pos=(5.08, 2.7),
    )


def fp_resistor_axial_1016(name: str = "R_Axial_P10.16mm") -> FootprintDef:
    """Axial resistor (1/4W or 1/2W): Pin 1 at (0,0), Pin 2 at (10.16,0), 0.8mm drill."""
    pads = [
        PadDef("1", "thru_hole", "circle", 0.0, 0.0, 1.6, 1.6, 0.8),
        PadDef("2", "thru_hole", "circle", 10.16, 0.0, 1.6, 1.6, 0.8),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (1.8, -1.4), (8.36, 1.4), 0.12),
        FootprintShape("line", "F.SilkS", (1.1, 0.0), (1.8, 0.0), 0.12),
        FootprintShape("line", "F.SilkS", (8.36, 0.0), (9.06, 0.0), 0.12),
        FootprintShape("rect", "F.Fab", (1.9, -1.3), (8.26, 1.3), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.3, -1.75), (11.46, 1.75), 0.05),
    ]
    return FootprintDef(
        name=name,
        descr="Axial resistor 10.16mm pitch (fits 1/4W and 1/2W), 0.8mm drill",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.3, -1.75, 11.46, 1.75),
        ref_pos=(5.08, -2.6),
        val_pos=(5.08, 2.6),
    )


def fp_resistor_cement_10w() -> FootprintDef:
    """10W axial ceramic cement power resistor (47-48mm x 10mm body, 53.34mm pitch, 1.2mm drill)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 2.6, 2.6, 1.2),
        PadDef("2", "thru_hole", "circle", 53.34, 0.0, 2.6, 2.6, 1.2),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (2.67, -5.25), (50.67, 5.25), 0.15),
        FootprintShape("line", "F.SilkS", (1.6, 0.0), (2.67, 0.0), 0.15),
        FootprintShape("line", "F.SilkS", (50.67, 0.0), (51.74, 0.0), 0.15),
        FootprintShape("rect", "F.Fab", (2.67, -5.0), (50.67, 5.0), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.8, -6.25), (55.14, 6.25), 0.05),
    ]
    return FootprintDef(
        name="R_Cement_10W_P53.34mm",
        descr="10W axial ceramic cement resistor (48x10mm body), 53.34mm pitch, 1.2mm drill",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.8, -6.25, 55.14, 6.25),
        ref_pos=(26.67, -2.0),
        val_pos=(26.67, 2.0),
    )


def fp_cap_disc_508() -> FootprintDef:
    """Ceramic disc capacitor 5.08mm pitch: Pin 1 at (0,0), Pin 2 at (5.08,0)."""
    pads = [
        PadDef("1", "thru_hole", "circle", 0.0, 0.0, 1.6, 1.6, 0.8),
        PadDef("2", "thru_hole", "circle", 5.08, 0.0, 1.6, 1.6, 0.8),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (1.05, -1.2), (4.03, 1.2), 0.12),
        FootprintShape("rect", "F.Fab", (0.5, -1.1), (4.58, 1.1), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.2, -1.6), (6.28, 1.6), 0.05),
    ]
    return FootprintDef(
        name="C_Disc_P5.08mm",
        descr="Ceramic capacitor 5.08mm pitch, 0.8mm drill",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.2, -1.6, 6.28, 1.6),
        ref_pos=(2.54, -2.5),
        val_pos=(2.54, 2.5),
    )


def fp_cap_radial_d63_p254() -> FootprintDef:
    """Radial electrolytic D6.3mm P2.54mm: Pin 1 (+) at (0,0), Pin 2 (-) at (2.54,0)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.8, 1.8, 0.9),
        PadDef("2", "thru_hole", "circle", 2.54, 0.0, 1.8, 1.8, 0.9),
    ]
    shapes = [
        FootprintShape("circle", "F.SilkS", (1.27, 0.0), (4.57, 0.0), 0.12),
        FootprintShape("circle", "F.Fab", (1.27, 0.0), (4.42, 0.0), 0.1),
        FootprintShape("rect", "F.CrtYd", (-2.25, -3.55), (4.79, 3.55), 0.05),
    ]
    return FootprintDef(
        name="CP_Radial_D6.3mm_P2.54mm",
        descr="Radial electrolytic D6.3mm P2.54mm, Pin 1 = +",
        pads=pads,
        shapes=shapes,
        texts=[FootprintText("+", "F.SilkS", -2.5, -1.5, 0.0, 0.9, 0.15)],
        crtyd=(-2.25, -3.55, 4.79, 3.55),
        ref_pos=(1.27, -4.4),
        val_pos=(1.27, 4.4),
    )


def fp_cap_radial_d10_p500() -> FootprintDef:
    """Radial electrolytic D10.0mm P5.00mm (16YXJ1000MT810X16): 13mm courtyard."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.8, 1.8, 0.9),
        PadDef("2", "thru_hole", "circle", 5.0, 0.0, 1.8, 1.8, 0.9),
    ]
    shapes = [
        FootprintShape("circle", "F.SilkS", (2.5, 0.0), (7.7, 0.0), 0.12),
        FootprintShape("circle", "F.Fab", (2.5, 0.0), (7.5, 0.0), 0.1),
        FootprintShape("rect", "F.CrtYd", (-4.0, -6.5), (9.0, 6.5), 0.05),
    ]
    return FootprintDef(
        name="CP_Radial_D10.0mm_P5.00mm",
        descr="Radial electrolytic 10x16mm P5.00mm (13mm courtyard for 16V/25V 1000uF), Pin 1 = +",
        pads=pads,
        shapes=shapes,
        texts=[FootprintText("+", "F.SilkS", -3.3, -2.0, 0.0, 1.0, 0.15)],
        crtyd=(-4.0, -6.5, 9.0, 6.5),
        ref_pos=(2.5, -6.4),
        val_pos=(2.5, 6.4),
    )


def fp_led_5mm() -> FootprintDef:
    """5mm through-hole LED: Pin 1=K (flat edge) at (0,0), Pin 2=A at (2.54,0)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.7, 1.7, 0.9),
        PadDef("2", "thru_hole", "circle", 2.54, 0.0, 1.7, 1.7, 0.9),
    ]
    shapes = [
        FootprintShape("circle", "F.SilkS", (1.27, 0.0), (4.07, 0.0), 0.12),
        FootprintShape("line", "F.SilkS", (-1.53, -1.6), (-1.53, 1.6), 0.15),  # Flat cathode mark
        FootprintShape("circle", "F.Fab", (1.27, 0.0), (3.77, 0.0), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.8, -3.1), (4.34, 3.1), 0.05),
    ]
    return FootprintDef(
        name="LED_D5.0mm_P2.54mm",
        descr="5mm THT LED, Pin 1 = Cathode (flat), Pin 2 = Anode",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.8, -3.1, 4.34, 3.1),
        ref_pos=(1.27, -4.0),
        val_pos=(1.27, 4.0),
    )


def fp_to220_vertical() -> FootprintDef:
    """TO-220-3 vertical (IRLB8721): 1=G (0,0), 2=D (2.54,0), 3=S (5.08,0), tab at -Y."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.9, 2.0, 1.1),
        PadDef("2", "thru_hole", "oval", 2.54, 0.0, 1.9, 2.0, 1.1),
        PadDef("3", "thru_hole", "oval", 5.08, 0.0, 1.9, 2.0, 1.1),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (-2.6, -3.3), (7.68, 1.4), 0.12),
        FootprintShape("line", "F.SilkS", (-2.6, -1.9), (7.68, -1.9), 0.15),  # Metal heatsink tab
        FootprintShape("rect", "F.Fab", (-2.46, -3.15), (7.54, 1.25), 0.1),
        FootprintShape("rect", "F.CrtYd", (-2.8, -3.5), (7.88, 1.6), 0.05),
    ]
    texts = [
        FootprintText("G", "F.SilkS", 0.0, 2.3, 0.0, 0.85, 0.15),
        FootprintText("D", "F.SilkS", 2.54, 2.3, 0.0, 0.85, 0.15),
        FootprintText("S", "F.SilkS", 5.08, 2.3, 0.0, 0.85, 0.15),
    ]
    return FootprintDef(
        name="TO-220-3_Vertical",
        descr="TO-220-3 Vertical MOSFET (IRLB8721), 1=G 2=D 3=S, 1.1mm drill",
        pads=pads,
        shapes=shapes,
        texts=texts,
        crtyd=(-2.8, -3.5, 7.88, 1.6),
        ref_pos=(2.54, -4.3),
        val_pos=(2.54, 3.6),
    )


def fp_header_1x03() -> FootprintDef:
    """3-pin 2.54mm male jumper header (J2): Pin 1 (0,0), Pin 2 (2.54,0), Pin 3 (5.08,0)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.7, 1.7, 1.0),
        PadDef("2", "thru_hole", "circle", 2.54, 0.0, 1.7, 1.7, 1.0),
        PadDef("3", "thru_hole", "circle", 5.08, 0.0, 1.7, 1.7, 1.0),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (-1.35, -1.35), (6.43, 1.35), 0.12),
        FootprintShape("rect", "F.Fab", (-1.27, -1.27), (6.35, 1.27), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.6, -1.6), (6.68, 1.6), 0.05),
    ]
    return FootprintDef(
        name="PinHeader_1x03_P2.54mm",
        descr="3-pin 2.54mm header, 1.0mm drill",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.6, -1.6, 6.68, 1.6),
        ref_pos=(2.54, -2.5),
        val_pos=(2.54, 2.5),
    )


def fp_pololu_u3v16f12() -> FootprintDef:
    """Pololu U3V16F12 3-pin boost socket (1=VOUT (0,0), 2=GND (2.54,0), 3=VIN (5.08,0)).

    13.1 x 8.1 mm module outline extends in +Y (from y=-1.5 to y=11.6) so tall parts
    keep clear of the plugged-in module PCB.
    """
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.7, 1.7, 1.0),
        PadDef("2", "thru_hole", "circle", 2.54, 0.0, 1.7, 1.7, 1.0),
        PadDef("3", "thru_hole", "circle", 5.08, 0.0, 1.7, 1.7, 1.0),
    ]
    # Header edge at y = -1.5..1.5, module PCB width 8.1mm centered on x=2.54 -> x in [-1.51, 6.59], y in [-1.5, 11.6]
    shapes = [
        FootprintShape("rect", "F.SilkS", (-1.51, -1.5), (6.59, 11.6), 0.12),
        FootprintShape("rect", "F.Fab", (-1.51, -1.5), (6.59, 11.6), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.8, -1.8), (6.88, 11.9), 0.05),
    ]
    texts = [
        FootprintText("VOUT", "F.SilkS", -0.2, 3.8, 90.0, 0.85, 0.15),
        FootprintText("GND", "F.SilkS", 2.54, 3.8, 90.0, 0.85, 0.15),
        FootprintText("VIN", "F.SilkS", 5.28, 3.8, 90.0, 0.85, 0.15),
    ]
    return FootprintDef(
        name="Pololu_U3V16F12_THT",
        descr="3-pin 2.54mm socket for Pololu U3V16F12 (1=VOUT, 2=GND, 3=VIN), 13.1x8.1mm",
        pads=pads,
        shapes=shapes,
        texts=texts,
        crtyd=(-1.8, -1.8, 6.88, 11.9),
        ref_pos=(2.54, 8.2),
        val_pos=(2.54, 10.2),
    )


def fp_bridge_w10m() -> FootprintDef:
    """W10M / W04M round bridge rectifier (5.08x5.08mm square grid, D9.8mm courtyard).

    Pin 1 (+) = (0,0), Pin 2 (~) = (0,5.08), Pin 3 (-) = (5.08,5.08), Pin 4 (~) = (5.08,0).
    """
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 2.0, 2.0, 1.0),
        PadDef("2", "thru_hole", "circle", 0.0, 5.08, 2.0, 2.0, 1.0),
        PadDef("3", "thru_hole", "circle", 5.08, 5.08, 2.0, 2.0, 1.0),
        PadDef("4", "thru_hole", "circle", 5.08, 0.0, 2.0, 2.0, 1.0),
    ]
    shapes = [
        # Flat edge on Pin 1-2 side + outer circle outline
        FootprintShape("line", "F.SilkS", (-1.6, -0.4), (-1.6, 5.48), 0.12),
        FootprintShape("circle", "F.SilkS", (2.54, 2.54), (7.44, 2.54), 0.12),
        FootprintShape("circle", "F.Fab", (2.54, 2.54), (7.44, 2.54), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.9, -2.65), (7.7, 7.73), 0.05),
    ]
    texts = [
        FootprintText("+", "F.SilkS", -1.8, -1.6, 0.0, 0.9, 0.15),
        FootprintText("~", "F.SilkS", -1.8, 6.7, 0.0, 0.9, 0.15),
        FootprintText("-", "F.SilkS", 6.8, 6.7, 0.0, 0.9, 0.15),
        FootprintText("~", "F.SilkS", 6.8, -1.6, 0.0, 0.9, 0.15),
    ]
    return FootprintDef(
        name="Diode_Bridge_W10M_Round",
        descr="W10M/W04M round bridge rectifier (5.08x5.08mm pitch, 1=+, 2=~, 3=-, 4=~)",
        pads=pads,
        shapes=shapes,
        texts=texts,
        crtyd=(-1.9, -2.65, 7.7, 7.73),
        ref_pos=(2.54, -3.5),
        val_pos=(2.54, 8.6),
    )


def fp_dip4_w762() -> FootprintDef:
    """DIP-4 W7.62mm IC socket for PC817: 1=A (0,0), 2=K (0,2.54), 3=E (7.62,2.54), 4=C (7.62,0)."""
    pads = [
        PadDef("1", "thru_hole", "roundrect", 0.0, 0.0, 1.7, 1.7, 0.9),
        PadDef("2", "thru_hole", "circle", 0.0, 2.54, 1.7, 1.7, 0.9),
        PadDef("3", "thru_hole", "circle", 7.62, 2.54, 1.7, 1.7, 0.9),
        PadDef("4", "thru_hole", "circle", 7.62, 0.0, 1.7, 1.7, 0.9),
    ]
    shapes = [
        FootprintShape("rect", "F.SilkS", (1.2, -1.35), (6.42, 3.89), 0.12),
        # Pin 1 U-notch at top
        FootprintShape("line", "F.SilkS", (2.8, -1.35), (3.81, -0.35), 0.12),
        FootprintShape("line", "F.SilkS", (3.81, -0.35), (4.82, -1.35), 0.12),
        FootprintShape("rect", "F.Fab", (0.635, -1.27), (6.985, 3.81), 0.1),
        FootprintShape("rect", "F.CrtYd", (-1.1, -1.6), (8.72, 4.14), 0.05),
    ]
    return FootprintDef(
        name="DIP-4_W7.62mm_Socket",
        descr="4-pin DIP socket 7.62mm row spacing for PC817 optocoupler, 0.9mm drill",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-1.1, -1.6, 8.72, 4.14),
        ref_pos=(3.81, -2.5),
        val_pos=(3.81, 5.0),
    )


def fp_mounting_hole_m3() -> FootprintDef:
    """3.2mm NPTH M3 mounting hole with 6.0mm courtyard clearance for screw head."""
    pads = [PadDef("", "np_thru_hole", "circle", 0.0, 0.0, 3.2, 3.2, 3.2)]
    shapes = [
        FootprintShape("circle", "F.SilkS", (0.0, 0.0), (2.8, 0.0), 0.12),
        FootprintShape("rect", "F.CrtYd", (-3.0, -3.0), (3.0, 3.0), 0.05),
    ]
    return FootprintDef(
        name="MountingHole_3.2mm_M3",
        descr="3.2mm non-plated M3 mounting hole",
        pads=pads,
        shapes=shapes,
        texts=[],
        crtyd=(-3.0, -3.0, 3.0, 3.0),
        ref_pos=(0.0, -4.0),
        val_pos=(0.0, 4.0),
        board_only=True,
    )


# ---------------------------------------------------------------------------
# PCB Builder + Geometric Self-Checker
# ---------------------------------------------------------------------------

class PCBBuilder:
    """Builds a KiCad 8 .kicad_pcb file and verifies geometry/connectivity."""

    def __init__(self, project_name: str, width: float, height: float, title: str) -> None:
        self.project_name = project_name
        self.width = width
        self.height = height
        self.title = title
        self.nets: dict[str, int] = {"": 0}
        self.footprints: list[PlacedFootprint] = []
        self.tracks: list[TrackSeg] = []
        self.vias: list[ViaItem] = []
        self.zones: list[CopperZone] = []
        self.keepouts: list[KeepoutZone] = []
        self.gr_lines: list[tuple[str, tuple[float, float], tuple[float, float], float, str]] = []
        self.gr_texts: list[tuple[str, str, float, float, float, float, float, str]] = []

    def net_id(self, name: str) -> int:
        if name not in self.nets:
            self.nets[name] = len(self.nets)
        return self.nets[name]

    def add_footprint(
        self,
        ref: str,
        value: str,
        fp_def: FootprintDef,
        x: float,
        y: float,
        angle: float = 0.0,
        sch_uuid: str | None = None,
        pad_nets: dict[str, str] | None = None,
        ref_pos_override: tuple[float, float] | None = None,
        ref_world_pos: tuple[float, float] | None = None,
        ref_angle: float = 0.0,
    ) -> PlacedFootprint:
        p_nets = pad_nets or {}
        for n in p_nets.values():
            if n:
                self.net_id(n)
        pf = PlacedFootprint(
            ref=ref,
            value=value,
            fp_def=fp_def,
            x=x,
            y=y,
            angle=angle,
            sch_uuid=sch_uuid,
            pad_nets=p_nets,
            ref_pos_override=ref_pos_override,
            ref_world_pos=ref_world_pos,
            ref_angle=ref_angle,
        )
        self.footprints.append(pf)
        return pf

    def pad_pos(self, ref: str, pad_num: str) -> tuple[float, float]:
        for pf in self.footprints:
            if pf.ref == ref:
                for p in pf.fp_def.pads:
                    if p.num == pad_num:
                        return pcb_transform(p.lx, p.ly, pf.x, pf.y, pf.angle)
        raise KeyError(f"Pad {ref}.{pad_num} not found")

    def add_track(self, net: str, layer: str, pts: list[tuple[float, float]], width: float) -> None:
        self.net_id(net)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            if math.hypot(x2 - x1, y2 - y1) > 1e-6:
                self.tracks.append(TrackSeg(net, layer, x1, y1, x2, y2, width))

    def add_via(self, net: str, x: float, y: float, size: float = 0.8, drill: float = 0.4) -> None:
        self.net_id(net)
        self.vias.append(ViaItem(net, x, y, size, drill))

    def add_copper_zone(self, zone: CopperZone) -> None:
        self.net_id(zone.net)
        self.zones.append(zone)

    def add_keepout(self, keepout: KeepoutZone) -> None:
        self.keepouts.append(keepout)

    def add_gr_line(self, layer: str, p1: tuple[float, float], p2: tuple[float, float], width: float = 0.15, stroke: str = "solid") -> None:
        self.gr_lines.append((layer, p1, p2, width, stroke))

    def add_dashed_box(self, layer: str, x1: float, y1: float, x2: float, y2: float, dash: float = 1.2, gap: float = 0.8, width: float = 0.15) -> None:
        for sx, sy, ex, ey in [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]:
            self.add_dashed_line(layer, (sx, sy), (ex, ey), dash, gap, width)

    def add_dashed_line(self, layer: str, p1: tuple[float, float], p2: tuple[float, float], dash: float = 1.2, gap: float = 0.8, width: float = 0.15) -> None:
        total = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if total < 1e-6:
            return
        ux, uy = (p2[0] - p1[0]) / total, (p2[1] - p1[1]) / total
        pos = 0.0
        while pos < total:
            end = min(total, pos + dash)
            self.add_gr_line(
                layer,
                (p1[0] + ux * pos, p1[1] + uy * pos),
                (p1[0] + ux * end, p1[1] + uy * end),
                width=width,
            )
            pos += dash + gap

    def add_gr_text(self, text: str, layer: str, x: float, y: float, angle: float = 0.0, size: float = 1.0, thickness: float = 0.15, justify: str = "") -> None:
        self.gr_texts.append((text, layer, x, y, angle, size, thickness, justify))

    def _emit_footprint(self, pf: PlacedFootprint) -> list[str]:
        fp = pf.fp_def
        uid = det_uuid(self.project_name, f"fp:{pf.ref}")
        if pf.ref_world_pos is not None:
            rx, ry = rotate_pt(pf.ref_world_pos[0] - pf.x, pf.ref_world_pos[1] - pf.y, pf.angle)
        elif pf.ref_pos_override is not None:
            rx, ry = pf.ref_pos_override
        else:
            rx, ry = fp.ref_pos
        vx, vy = fp.val_pos
        hide_ref = " (hide yes)" if fp.board_only else ""
        lines = [
            f'\t(footprint "{fp.name}"',
            '\t\t(layer "F.Cu")',
            f'\t\t(uuid "{uid}")',
            f"\t\t(at {fmt(pf.x)} {fmt(pf.y)} {fmt(pf.angle)})",
            f'\t\t(descr "{fp.descr}")',
            f'\t\t(property "Reference" "{pf.ref}" (at {fmt(rx)} {fmt(ry)} {fmt(pf.ref_angle)}) (layer "F.SilkS"){hide_ref} (uuid "{det_uuid(self.project_name, f"fpr:{pf.ref}")}") (effects (font (size 1 1) (thickness 0.15))))',
            f'\t\t(property "Value" "{pf.value}" (at {fmt(vx)} {fmt(vy)} {fmt(pf.angle)}) (layer "F.Fab") (hide yes) (uuid "{det_uuid(self.project_name, f"fpv:{pf.ref}")}") (effects (font (size 1 1) (thickness 0.15))))',
        ]
        if pf.sch_uuid:
            lines.append(f'\t\t(path "/{pf.sch_uuid}")')
            lines.append('\t\t(sheetname "/")')
            lines.append(f'\t\t(sheetfile "{self.project_name}.kicad_sch")')
        if fp.board_only:
            lines.append("\t\t(attr board_only exclude_from_pos_files exclude_from_bom)")
        else:
            lines.append("\t\t(attr through_hole)")

        for idx, sh in enumerate(fp.shapes):
            suid = det_uuid(self.project_name, f"fpsh:{pf.ref}:{idx}")
            if sh.kind == "line":
                lines.append(
                    f"\t\t(fp_line (start {fmt(sh.p1[0])} {fmt(sh.p1[1])}) (end {fmt(sh.p2[0])} {fmt(sh.p2[1])}) "
                    f'(stroke (width {fmt(sh.width)}) (type solid)) (layer "{sh.layer}") (uuid "{suid}"))'
                )
            elif sh.kind == "rect":
                lines.append(
                    f"\t\t(fp_rect (start {fmt(sh.p1[0])} {fmt(sh.p1[1])}) (end {fmt(sh.p2[0])} {fmt(sh.p2[1])}) "
                    f'(stroke (width {fmt(sh.width)}) (type solid)) (fill {sh.fill}) (layer "{sh.layer}") (uuid "{suid}"))'
                )
            elif sh.kind == "circle":
                lines.append(
                    f"\t\t(fp_circle (center {fmt(sh.p1[0])} {fmt(sh.p1[1])}) (end {fmt(sh.p2[0])} {fmt(sh.p2[1])}) "
                    f'(stroke (width {fmt(sh.width)}) (type solid)) (fill {sh.fill}) (layer "{sh.layer}") (uuid "{suid}"))'
                )

        for idx, tx in enumerate(fp.texts):
            tuid = det_uuid(self.project_name, f"fptx:{pf.ref}:{idx}")
            lines.append(
                f'\t\t(fp_text user "{tx.text}" (at {fmt(tx.lx)} {fmt(tx.ly)} {fmt(tx.angle)}) '
                f'(layer "{tx.layer}") (uuid "{tuid}") '
                f"(effects (font (size {fmt(tx.size)} {fmt(tx.size)}) (thickness {fmt(tx.thickness)}))))"
            )

        for idx, pad in enumerate(fp.pads):
            puid = det_uuid(self.project_name, f"fppad:{pf.ref}:{pad.num}:{idx}")
            net_name = pf.pad_nets.get(pad.num, "")
            nid = self.nets.get(net_name, 0) if net_name else 0
            rr_str = " (roundrect_rratio 0.15)" if pad.shape == "roundrect" else ""
            if pad.pad_type == "np_thru_hole":
                lines.append(
                    f'\t\t(pad "" np_thru_hole {pad.shape} (at {fmt(pad.lx)} {fmt(pad.ly)}) '
                    f"(size {fmt(pad.w)} {fmt(pad.h)}) (drill {fmt(pad.drill)}) "
                    f'(layers "*.Cu" "*.Mask") (uuid "{puid}"))'
                )
            else:
                net_line = f' (net {nid} "{net_name}")' if net_name else ""
                lines.append(
                    f'\t\t(pad "{pad.num}" thru_hole {pad.shape} (at {fmt(pad.lx)} {fmt(pad.ly)} {fmt(pf.angle)}) '
                    f"(size {fmt(pad.w)} {fmt(pad.h)}) (drill {fmt(pad.drill)}) "
                    f'(layers "*.Cu" "*.Mask") (remove_unused_layers no){rr_str}{net_line} (uuid "{puid}"))'
                )

        lines.append("\t)")
        return lines

    def build(self) -> str:
        lines: list[str] = [
            "(kicad_pcb",
            "\t(version 20240108)",
            '\t(generator "pcbnew")',
            '\t(generator_version "8.0")',
            "\t(general",
            "\t\t(thickness 1.6)",
            "\t\t(legacy_teardrops no)",
            "\t)",
            '\t(paper "A4")',
            "\t(title_block",
            f'\t\t(title "{self.title}")',
            '\t\t(rev "1.0")',
            "\t)",
            "\t(layers",
            '\t\t(0 "F.Cu" signal)',
            '\t\t(31 "B.Cu" signal)',
            '\t\t(32 "B.Adhes" user "B.Adhesive")',
            '\t\t(33 "F.Adhes" user "F.Adhesive")',
            '\t\t(34 "B.Paste" user)',
            '\t\t(35 "F.Paste" user)',
            '\t\t(36 "B.SilkS" user "B.Silkscreen")',
            '\t\t(37 "F.SilkS" user "F.Silkscreen")',
            '\t\t(38 "B.Mask" user)',
            '\t\t(39 "F.Mask" user)',
            '\t\t(40 "Dwgs.User" user "User.Drawings")',
            '\t\t(41 "Cmts.User" user "User.Comments")',
            '\t\t(42 "Eco1.User" user "User.Eco1")',
            '\t\t(43 "Eco2.User" user "User.Eco2")',
            '\t\t(44 "Edge.Cuts" user)',
            '\t\t(45 "Margin" user)',
            '\t\t(46 "B.CrtYd" user "B.Courtyard")',
            '\t\t(47 "F.CrtYd" user "F.Courtyard")',
            '\t\t(48 "B.Fab" user)',
            '\t\t(49 "F.Fab" user)',
            "\t)",
            "\t(setup",
            "\t\t(pad_to_mask_clearance 0.05)",
            "\t\t(allow_soldermask_bridges_in_footprints no)",
            "\t\t(pcbplotparams",
            "\t\t\t(layerselection 0x00010fc_ffffffff)",
            "\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)",
            "\t\t\t(disableapertmacros no)",
            "\t\t\t(usegerberextensions no)",
            "\t\t\t(usegerberattributes yes)",
            "\t\t\t(usegerberadvancedattributes yes)",
            "\t\t\t(creategerberjobfile no)",
            "\t\t\t(svgprecision 6)",
            "\t\t\t(excludeedgelayer yes)",
            "\t\t\t(plotframeref no)",
            "\t\t\t(viasonmask no)",
            "\t\t\t(mode 1)",
            "\t\t\t(useauxorigin no)",
            "\t\t\t(hpglpennumber 1)",
            "\t\t\t(hpglpenspeed 20)",
            "\t\t\t(hpglpendiameter 15.000000)",
            "\t\t\t(pdf_front_fp_property_popups yes)",
            "\t\t\t(pdf_back_fp_property_popups yes)",
            "\t\t\t(dxfpolygonmode yes)",
            "\t\t\t(dxfimperialunits yes)",
            "\t\t\t(dxfusepcbnewfont yes)",
            "\t\t\t(psnegative no)",
            "\t\t\t(psa4output no)",
            "\t\t\t(plot_black_and_white yes)",
            "\t\t\t(sketchpadsonfab no)",
            "\t\t\t(plotpadnumbers no)",
            "\t\t\t(hidednponfab no)",
            "\t\t\t(sketchdnponfab yes)",
            "\t\t\t(crossoutdnponfab yes)",
            "\t\t\t(subtractmaskfromsilk no)",
            "\t\t\t(outputformat 1)",
            "\t\t\t(mirror no)",
            "\t\t\t(drillshape 1)",
            "\t\t\t(scaleselection 1)",
            '\t\t\t(outputdirectory "gerbers/")',
            "\t\t)",
            "\t)",
        ]

        for name, nid in sorted(self.nets.items(), key=lambda kv: kv[1]):
            lines.append(f'\t(net {nid} "{name}")')

        for pf in self.footprints:
            lines.extend(self._emit_footprint(pf))

        # Board outline (Edge.Cuts)
        outline_uid = det_uuid(self.project_name, "edge_cuts")
        lines.append(
            f"\t(gr_rect (start 0 0) (end {fmt(self.width)} {fmt(self.height)}) "
            f'(stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{outline_uid}"))'
        )

        for idx, (layer, p1, p2, width, stroke) in enumerate(self.gr_lines):
            uid = det_uuid(self.project_name, f"grline:{idx}:{layer}:{p1}:{p2}")
            lines.append(
                f"\t(gr_line (start {fmt(p1[0])} {fmt(p1[1])}) (end {fmt(p2[0])} {fmt(p2[1])}) "
                f'(stroke (width {fmt(width)}) (type {stroke})) (layer "{layer}") (uuid "{uid}"))'
            )

        for idx, (text, layer, x, y, angle, size, thickness, justify) in enumerate(self.gr_texts):
            uid = det_uuid(self.project_name, f"grtext:{idx}:{layer}:{x}:{y}:{text}")
            just_str = f" (justify {justify})" if justify else ""
            lines.append(
                f'\t(gr_text "{text}" (at {fmt(x)} {fmt(y)} {fmt(angle)}) (layer "{layer}") (uuid "{uid}") '
                f"(effects (font (size {fmt(size)} {fmt(size)}) (thickness {fmt(thickness)})){just_str}))"
            )

        for idx, seg in enumerate(self.tracks):
            uid = det_uuid(self.project_name, f"seg:{idx}:{seg.net}:{seg.layer}:{seg.x1}:{seg.y1}")
            lines.append(
                f"\t(segment (start {fmt(seg.x1)} {fmt(seg.y1)}) (end {fmt(seg.x2)} {fmt(seg.y2)}) "
                f'(width {fmt(seg.width)}) (layer "{seg.layer}") (net {self.nets[seg.net]}) (uuid "{uid}"))'
            )

        for idx, via in enumerate(self.vias):
            uid = det_uuid(self.project_name, f"via:{idx}:{via.net}:{via.x}:{via.y}")
            lines.append(
                f"\t(via (at {fmt(via.x)} {fmt(via.y)}) (size {fmt(via.size)}) (drill {fmt(via.drill)}) "
                f'(layers "F.Cu" "B.Cu") (net {self.nets[via.net]}) (uuid "{uid}"))'
            )

        for z in self.zones:
            uid = det_uuid(self.project_name, f"zone:{z.name}:{z.layer}")
            pts_str = " ".join(f"(xy {fmt(px)} {fmt(py)})" for px, py in z.pts)
            lines.extend([
                "\t(zone",
                f"\t\t(net {self.nets[z.net]})",
                f'\t\t(net_name "{z.net}")',
                f'\t\t(layer "{z.layer}")',
                f'\t\t(uuid "{uid}")',
                f'\t\t(name "{z.name}")',
                "\t\t(hatch edge 0.5)",
                f"\t\t(connect_pads (clearance {fmt(z.clearance)}))",
                f"\t\t(min_thickness {fmt(z.min_thickness)})",
                "\t\t(filled_areas_thickness no)",
                f"\t\t(fill yes (thermal_gap {fmt(z.thermal_gap)}) (thermal_bridge_width {fmt(z.thermal_bridge)}))",
                "\t\t(polygon",
                f"\t\t\t(pts {pts_str})",
                "\t\t)",
                "\t)",
            ])

        for ko in self.keepouts:
            uid = det_uuid(self.project_name, f"keepout:{ko.name}")
            pts_str = " ".join(f"(xy {fmt(px)} {fmt(py)})" for px, py in ko.pts)
            layers_str = " ".join(f'"{ly}"' for ly in ko.layers)
            lines.extend([
                "\t(zone",
                "\t\t(net 0)",
                '\t\t(net_name "")',
                f"\t\t(layers {layers_str})",
                f'\t\t(uuid "{uid}")',
                f'\t\t(name "{ko.name}")',
                "\t\t(hatch edge 0.5)",
                "\t\t(connect_pads (clearance 0))",
                "\t\t(min_thickness 0.25)",
                "\t\t(keepout",
                f"\t\t\t(tracks {ko.tracks})",
                f"\t\t\t(vias {ko.vias})",
                f"\t\t\t(pads {ko.pads})",
                f"\t\t\t(copperpour {ko.copperpour})",
                f"\t\t\t(footprints {ko.footprints})",
                "\t\t)",
                "\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))",
                "\t\t(polygon",
                f"\t\t\t(pts {pts_str})",
                "\t\t)",
                "\t)",
            ])

        lines.append(")")
        return "\n".join(lines) + "\n"

    def verify(self, min_clearance: float = 0.2, edge_clearance: float = 0.5, isolation_x_range: tuple[float, float] | None = None) -> list[str]:
        """Run geometric connectivity, clearance, courtyard, silkscreen, keepout, and thermal checks."""
        errors: list[str] = []

        # Collect world-space pad descriptors
        pad_records: list[tuple[str, str, float, float, float, float]] = []  # (id, net, x, y, r_cu, r_drill)
        for pf in self.footprints:
            for pad in pf.fp_def.pads:
                wx, wy = pcb_transform(pad.lx, pad.ly, pf.x, pf.y, pf.angle)
                net = pf.pad_nets.get(pad.num, "")
                r_cu = max(pad.w, pad.h) / 2.0
                r_drill = pad.drill / 2.0
                pad_records.append((f"{pf.ref}.{pad.num}", net, wx, wy, r_cu, r_drill))
                # Edge clearance check for copper pads
                if pad.pad_type != "np_thru_hole":
                    if wx - r_cu < edge_clearance - 1e-6 or wx + r_cu > self.width - edge_clearance + 1e-6:
                        errors.append(f"Edge clearance X violation on pad {pf.ref}.{pad.num} at ({wx:.2f}, {wy:.2f})")
                    if wy - r_cu < edge_clearance - 1e-6 or wy + r_cu > self.height - edge_clearance + 1e-6:
                        errors.append(f"Edge clearance Y violation on pad {pf.ref}.{pad.num} at ({wx:.2f}, {wy:.2f})")

        # 1. Courtyard overlap check
        crtyd_boxes: list[tuple[str, float, float, float, float]] = []
        for pf in self.footprints:
            cx1, cy1, cx2, cy2 = pf.fp_def.crtyd
            corners = [
                pcb_transform(cx1, cy1, pf.x, pf.y, pf.angle),
                pcb_transform(cx2, cy1, pf.x, pf.y, pf.angle),
                pcb_transform(cx2, cy2, pf.x, pf.y, pf.angle),
                pcb_transform(cx1, cy2, pf.x, pf.y, pf.angle),
            ]
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            crtyd_boxes.append((pf.ref, min(xs), min(ys), max(xs), max(ys)))

        for i in range(len(crtyd_boxes)):
            r1, ax1, ay1, ax2, ay2 = crtyd_boxes[i]
            for j in range(i + 1, len(crtyd_boxes)):
                r2, bx1, by1, bx2, by2 = crtyd_boxes[j]
                if ax1 < bx2 - 1e-4 and ax2 > bx1 + 1e-4 and ay1 < by2 - 1e-4 and ay2 > by1 + 1e-4:
                    errors.append(f"Courtyard overlap between {r1} and {r2}")

        # 2. Pad-to-pad clearance
        for i in range(len(pad_records)):
            id1, n1, x1, y1, rc1, _ = pad_records[i]
            for j in range(i + 1, len(pad_records)):
                id2, n2, x2, y2, rc2, _ = pad_records[j]
                if n1 and n1 == n2:
                    continue
                gap = math.hypot(x2 - x1, y2 - y1) - rc1 - rc2
                if gap < min_clearance - 1e-6:
                    errors.append(f"Pad clearance {gap:.3f}mm < {min_clearance}mm between {id1} and {id2}")

        # 3. Track-to-track and track-to-pad clearances
        for i, t1 in enumerate(self.tracks):
            for t2 in self.tracks[i + 1:]:
                if t1.net == t2.net or t1.layer != t2.layer:
                    continue
                d = dist_seg_to_seg((t1.x1, t1.y1), (t1.x2, t1.y2), (t2.x1, t2.y1), (t2.x2, t2.y2))
                gap = d - (t1.width + t2.width) / 2.0
                if gap < min_clearance - 1e-6:
                    errors.append(f"Track clearance {gap:.3f}mm < {min_clearance}mm between {t1.net} and {t2.net} on {t1.layer}")

            for pid, pnet, px, py, rc, _ in pad_records:
                if pnet == t1.net:
                    continue
                d = dist_pt_to_seg(px, py, t1.x1, t1.y1, t1.x2, t1.y2)
                gap = d - rc - t1.width / 2.0
                if gap < min_clearance - 1e-6:
                    errors.append(f"Track-to-pad clearance {gap:.3f}mm between track {t1.net} and pad {pid}")

        # 4. Thermal relief check: no B.Cu non-GND track within 1.5mm of GND pad
        for t in self.tracks:
            if t.layer == "B.Cu" and t.net != "GND":
                for pid, pnet, px, py, rc, _ in pad_records:
                    if pnet == "GND":
                        d = dist_pt_to_seg(px, py, t.x1, t.y1, t.x2, t.y2)
                        if d - rc - t.width / 2.0 < 1.5:
                            errors.append(f"B.Cu trace {t.net} too close to GND pad {pid} (risk of starved thermal)")

        # 5. Connectivity check per net via union-find of tracks/vias/pads (zone-poured nets checked for zone inclusion)
        zone_nets = {z.net: z for z in self.zones}
        nets_pads: dict[str, list[tuple[str, float, float]]] = {}
        for pid, pnet, px, py, _, _ in pad_records:
            if pnet:
                nets_pads.setdefault(pnet, []).append((pid, px, py))

        for net, plist in nets_pads.items():
            if len(plist) <= 1:
                continue
            if net in zone_nets:
                # Verify all pads on zone net sit inside zone polygon bbox (and outside keepouts)
                z = zone_nets[net]
                zxs, zys = [p[0] for p in z.pts], [p[1] for p in z.pts]
                for pid, px, py in plist:
                    if not (min(zxs) <= px <= max(zxs) and min(zys) <= py <= max(zys)):
                        errors.append(f"Zone net pad {pid} ({net}) outside zone {z.name}")
                continue
            # Graph connectivity of pads and track endpoints
            nodes: list[tuple[float, float]] = [(px, py) for _, px, py in plist]
            adj: dict[int, set[int]] = {i: set() for i in range(len(nodes))}

            def get_node(x: float, y: float) -> int:
                for idx, (nx, ny) in enumerate(nodes):
                    if math.hypot(nx - x, ny - y) < 0.05:
                        return idx
                idx = len(nodes)
                nodes.append((x, y))
                adj[idx] = set()
                return idx

            for t in self.tracks:
                if t.net == net:
                    u = get_node(t.x1, t.y1)
                    v = get_node(t.x2, t.y2)
                    adj[u].add(v)
                    adj[v].add(u)
                    # Check T-junctions onto existing nodes
                    for idx, (nx, ny) in enumerate(nodes):
                        if idx not in (u, v) and dist_pt_to_seg(nx, ny, t.x1, t.y1, t.x2, t.y2) < 0.05:
                            adj[u].add(idx)
                            adj[idx].add(u)
            seen = {0}
            stack = [0]
            while stack:
                cur = stack.pop()
                for nxt in adj[cur]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            missing = [plist[i][0] for i in range(len(plist)) if i not in seen]
            if missing:
                errors.append(f"Unconnected pads on net '{net}': {missing}")

        # 6. Keepout check on pads and tracks
        for ko in self.keepouts:
            kxs, kys = [p[0] for p in ko.pts], [p[1] for p in ko.pts]
            kx1, kx2, ky1, ky2 = min(kxs), max(kxs), min(kys), max(kys)
            if ko.pads == "not_allowed":
                for pid, _, px, py, rc, _ in pad_records:
                    if kx1 - rc < px < kx2 + rc and ky1 - rc < py < ky2 + rc:
                        # Check exact polygon containment using bounding sub-boxes or point test
                        if _point_in_poly(px, py, ko.pts):
                            errors.append(f"Pad {pid} inside keepout '{ko.name}'")
            if ko.tracks == "not_allowed":
                for t in self.tracks:
                    if t.layer in ko.layers:
                        if _seg_intersects_poly((t.x1, t.y1), (t.x2, t.y2), ko.pts):
                            errors.append(f"Track {t.net} ({t.layer}) enters keepout '{ko.name}'")

        # 7. Isolation corridor check (Sensor board)
        if isolation_x_range:
            ix1, ix2 = isolation_x_range
            for pid, pnet, px, py, rc, _ in pad_records:
                if px + rc > ix1 and px - rc < ix2:
                    errors.append(f"Pad {pid} ({pnet}) intrudes into isolation gap [{ix1}, {ix2}]")
            for t in self.tracks:
                if max(t.x1, t.x2) + t.width / 2 > ix1 and min(t.x1, t.x2) - t.width / 2 < ix2:
                    errors.append(f"Track {t.net} intrudes into isolation gap [{ix1}, {ix2}]")

        # 8. Silkscreen-over-pad check
        for pf in self.footprints:
            for sh in pf.fp_def.shapes:
                if sh.layer == "F.SilkS" and sh.kind == "line":
                    p1 = pcb_transform(sh.p1[0], sh.p1[1], pf.x, pf.y, pf.angle)
                    p2 = pcb_transform(sh.p2[0], sh.p2[1], pf.x, pf.y, pf.angle)
                    for pid, _, px, py, rc, _ in pad_records:
                        if dist_pt_to_seg(px, py, p1[0], p1[1], p2[0], p2[1]) < rc + 0.08:
                            errors.append(f"Silkscreen line of {pf.ref} overlaps pad {pid}")

        return errors


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
    return inside


def _seg_intersects_poly(p1: tuple[float, float], p2: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    if _point_in_poly(p1[0], p1[1], poly) or _point_in_poly(p2[0], p2[1], poly):
        return True
    n = len(poly)
    for i in range(n):
        if _segments_intersect(p1, p2, poly[i], poly[(i + 1) % n]):
            return True
    return False


def write_project_files(
    out_dir: pathlib.Path,
    project_name: str,
    sch: SchematicBuilder,
    pcb: PCBBuilder,
    extra_netclasses: list[dict] | None = None,
) -> pathlib.Path:
    """Write .kicad_pro, .kicad_sch, .kicad_pcb, and <project>.zip to out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pro_path = out_dir / f"{project_name}.kicad_pro"
    sch_path = out_dir / f"{project_name}.kicad_sch"
    pcb_path = out_dir / f"{project_name}.kicad_pcb"
    zip_path = out_dir / f"{project_name}.zip"

    pro_path.write_text(build_kicad_pro(project_name, sch.root_uuid, extra_netclasses), encoding="utf-8")
    sch_path.write_text(sch.build(), encoding="utf-8")
    pcb_path.write_text(pcb.build(), encoding="utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(pro_path, arcname=pro_path.name)
        zf.write(sch_path, arcname=sch_path.name)
        zf.write(pcb_path, arcname=pcb_path.name)

    return zip_path
