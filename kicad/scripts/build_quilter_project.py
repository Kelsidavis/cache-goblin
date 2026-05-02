#!/usr/bin/env python3
"""
Build a Quilter-ready KiCad project at kicad-quilter/.

Quilter's input requirements (per docs.quilter.ai):
  - One valid closed board outline on Edge.Cuts.
  - All component footprints pre-loaded.
  - Valid netlist matching the schematic.
  - Components Quilter should place: OUTSIDE the board outline.
  - Components Quilter should leave alone: INSIDE the outline (locked).
  - Pre-routed copper inside the outline is treated as locked.
  - Ground layer should be named 'ground' or 'gnd'; power layer
    'power' or 'pwr'.

Strategy for the cache card:
  - The slot connector (J1) MUST be at the bottom edge of the card —
    its gold fingers cross the board outline. We pre-place it locked.
  - Everything else (CPLD, SRAMs, caps, resistors, JTAG header) goes
    above the outline at negative Y, in a row, for Quilter to place.
  - No traces. Quilter routes from scratch.
  - Inner layer 1 user-named "gnd"; inner layer 2 user-named "pwr".

Output:
  kicad-quilter/cache6400.kicad_pro
  kicad-quilter/cache6400.kicad_sch  (copy of the main schematic)
  kicad-quilter/cache6400.kicad_pcb
  kicad-quilter/footprints/cache6400.pretty/  (symlinks to kicad/footprints/...)
"""

from __future__ import annotations
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:
    print("apt install python3-yaml", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pin_maps import PIN_MAPS  # noqa: E402

YAML_PATH = ROOT / "docs" / "connectivity.yaml"
SRC_SCH   = ROOT / "kicad" / "cache6400.kicad_sch"
SRC_PRO   = ROOT / "kicad" / "cache6400.kicad_pro"
SRC_FP    = ROOT / "kicad" / "footprints" / "cache6400.pretty"

# Must match the constants in build_schematic.py for sch ↔ pcb linkage.
PROJECT_NS = uuid.UUID("11111111-2222-3333-4444-555555555555")
SHEET_UUID = str(uuid.uuid5(PROJECT_NS, "cache6400/sheet"))


def stable_uuid(kind: str, refdes: str) -> str:
    return str(uuid.uuid5(PROJECT_NS, f"{kind}:{refdes}"))

OUT_DIR = ROOT / "kicad-quilter"
OUT_PCB = OUT_DIR / "cache6400.kicad_pcb"
OUT_SCH = OUT_DIR / "cache6400.kicad_sch"
OUT_PRO = OUT_DIR / "cache6400.kicad_pro"
OUT_FP_DIR = OUT_DIR / "footprints" / "cache6400.pretty"

BOARD_W = 114.0
BOARD_H = 48.0
NOTCH_W = 3.0
NOTCH_DEPTH = 5.0
END_MARGIN = 3.835  # symmetric: (CARD_W - 79*PITCH - 2*NOTCH_W) / 2
PITCH = 1.27
GROUP_PINS = (35, 25, 20)

# Name on silkscreen — printed in italic on both faces.
DESIGNER_NAME = "Kelsi Davis"

FP_DIRS = [
    SRC_FP,
    Path("/usr/share/kicad/footprints/Package_QFP.pretty"),
    Path("/usr/share/kicad/footprints/Package_SO.pretty"),
    Path("/usr/share/kicad/footprints/Connector_PinHeader_1.27mm.pretty"),
    Path("/usr/share/kicad/footprints/Capacitor_SMD.pretty"),
    Path("/usr/share/kicad/footprints/Resistor_SMD.pretty"),
    Path("/usr/share/kicad/footprints/LED_SMD.pretty"),
]


@dataclass
class Place:
    refdes: str
    x: float
    y: float
    rot: int
    layer: str
    locked: bool = False


# ---------------------------------------------------------------------
# Placement plan for Quilter:
#   - J1 inside outline, LOCKED.
#   - Everything else above the outline at y=-15 (negative Y is above
#     the board, since Edge.Cuts spans y=0..38).
# ---------------------------------------------------------------------
PLACEMENTS: list[Place] = [
    # Everything locked inside the outline. Quilter does ROUTING only —
    # no placement work, no aesthetic surprises. Layout mirrors the
    # original IDT7MP6071 (controller + tag on front, 8 SRAMs in a row
    # on back), with each SRAM byte aligned over its data-bus slot pins
    # so the data lines route in straight short runs.

    # Vertical layout (y from top):
    #   0 .. 9    silkscreen band (CACHE GOBLIN title, REV/warnings, signature)
    #   9 .. 22   FRONT-side components: CPLD + tag SRAM + JTAG, plus
    #              decoupling caps and pull resistors in gaps
    #  22 .. 42   BACK-side components: 8 data SRAMs in a row
    #  42 .. 44   clearance gap to gold fingers
    #  44 .. 48   gold-finger area (no components)

    # Slot connector centred on the 48 mm card.
    Place("J1", 57.0, 24.0, 0, "F.Cu", locked=True),

    # FRONT — controller in the middle, tag SRAM next to it, JTAG far left.
    Place("U1",   57.0, 15.0,  0, "F.Cu", locked=True),   # CPLD 14×14, body 8..22
    Place("U10",  85.0, 15.0, 90, "F.Cu", locked=True),   # tag SRAM rotated, body 18×10 -> 10..20
    Place("J2",   18.0, 15.0, 90, "F.Cu", locked=True),   # JTAG header rotated
    # CPLD decoupling caps tight to the CPLD body (left and right edges).
    Place("C3",   48.0, 22.0, 0, "F.Cu", locked=True),    # CPLD decap (left of CPLD)
    Place("C4",   66.0, 22.0, 0, "F.Cu", locked=True),    # CPLD decap (right of CPLD)
    Place("R1",   75.0, 22.0, 0, "F.Cu", locked=True),    # L2_PRSNT pull
    Place("R2",   95.0, 22.0, 0, "F.Cu", locked=True),    # /WT pull

    # Bulk bypass caps placed close to slot so the trace path to their
    # bypassed pin is < 1 cm. C1 near +5V slot pin 13 (x≈19), C2 near
    # +3.3V slot pin 43 (x≈58, midpoint of the +3.3V pin span).
    Place("C1",   19.0, 38.0, 0, "F.Cu", locked=True),    # +5V bulk near pin 13
    Place("C2",   58.0, 38.0, 0, "F.Cu", locked=True),    # +3.3V bulk near pin 43

    # Diagnostic LEDs — spaced 5 mm apart to clear pad clearances.
    # Order left-to-right: PWR, 3V3, HIT, ACT.
    Place("D1",   90.0, 26.0, 0, "F.Cu", locked=True),    # PWR (green)
    Place("D2",   95.0, 26.0, 0, "F.Cu", locked=True),    # 3V3 (green)
    Place("D3",  100.0, 26.0, 0, "F.Cu", locked=True),    # HIT (yellow)
    Place("D4",  105.0, 26.0, 0, "F.Cu", locked=True),    # ACT (red)
    Place("R3",   90.0, 30.0, 0, "F.Cu", locked=True),    # D1 cathode → GND
    Place("R4",   95.0, 30.0, 0, "F.Cu", locked=True),    # D2 cathode → GND
    Place("R5",  100.0, 30.0, 0, "F.Cu", locked=True),    # D3 anode-side
    Place("R6",  105.0, 30.0, 0, "F.Cu", locked=True),    # D4 anode-side

    # BACK — 8 data SRAMs in a row, byte-aligned with their slot pins:
    # bytes 3/7/2/6 cover front pins 1-35 / back pins 81-115 (left half),
    # bytes 5/1/4/0 cover front pins 61-80 / back pins 141-160 (right half).
    # Body 10×20 each, centred at y=32 → y=22..42, clear of the gold
    # fingers (y=44+) and the front-side components (y<22).
    Place("U5",   8.0, 32.0, 0, "B.Cu", locked=True),     # byte 3 (D24..D31)
    Place("U9",  20.0, 32.0, 0, "B.Cu", locked=True),     # byte 7 (D56..D63 LSB)
    Place("U4",  32.0, 32.0, 0, "B.Cu", locked=True),     # byte 2 (D16..D23)
    Place("U8",  44.0, 32.0, 0, "B.Cu", locked=True),     # byte 6 (D48..D55)
    Place("U7",  72.0, 32.0, 0, "B.Cu", locked=True),     # byte 5 (D40..D47)
    Place("U3",  82.0, 32.0, 0, "B.Cu", locked=True),     # byte 1 (D8..D15)
    Place("U6",  93.0, 32.0, 0, "B.Cu", locked=True),     # byte 4 (D32..D39)
    Place("U2", 105.0, 32.0, 0, "B.Cu", locked=True),     # byte 0 (D0..D7 MSB)
]


# ---------------------------------------------------------------------
# Footprint loading + rewriting (copied from build_pcb.py for self-contained generator)
# ---------------------------------------------------------------------
_PAD_NUMBER_RE = re.compile(r'\(pad\s+"?([^\s")]+)"?\s+')


def find_footprint_file(fp_lib_name: str) -> Path:
    if ":" in fp_lib_name:
        _, name = fp_lib_name.split(":", 1)
    else:
        name = fp_lib_name
    for d in FP_DIRS:
        p = d / f"{name}.kicad_mod"
        if p.exists():
            return p
    raise FileNotFoundError(f"footprint not found: {fp_lib_name}")


def rewrite_footprint(
    fp_text: str,
    fp_lib_name: str,
    refdes: str,
    place: Place,
    pin_to_net: dict[str, tuple[int, str]],
) -> str:
    s = fp_text.strip()
    assert s.startswith("(footprint"), s[:30]
    first_nl = s.find("\n")
    body = s[first_nl + 1:].rstrip()
    if body.endswith(")"):
        body = body[:-1].rstrip()

    out_lines = []
    for line in body.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("(pad "):
            m = _PAD_NUMBER_RE.match(stripped)
            if m:
                pin_no = m.group(1)
                net_info = pin_to_net.get(pin_no)
                if net_info:
                    code, name = net_info
                    if line.rstrip().endswith(")"):
                        line = line.rstrip()[:-1] + f' (net {code} "{name}"))'
        out_lines.append(line)

    body_with_nets = "\n".join(out_lines)

    if place.layer == "B.Cu":
        body_with_nets = re.sub(r'\bF\.Cu\b',    'B.Cu',    body_with_nets)
        body_with_nets = re.sub(r'\bF\.Mask\b',  'B.Mask',  body_with_nets)
        body_with_nets = re.sub(r'\bF\.Paste\b', 'B.Paste', body_with_nets)
        body_with_nets = re.sub(r'\bF\.SilkS\b', 'B.SilkS', body_with_nets)
        body_with_nets = re.sub(r'\bF\.Fab\b',   'B.Fab',   body_with_nets)
        body_with_nets = re.sub(r'\bF\.CrtYd\b', 'B.CrtYd', body_with_nets)

    sym_uuid = stable_uuid("symbol", refdes)
    fp_uuid  = stable_uuid("footprint", refdes)
    locked_attr = "locked " if place.locked else ""
    header = (
        f'(footprint "{fp_lib_name}" {locked_attr}(layer "{place.layer}") '
        f'(tedit 12345678) (tstamp {fp_uuid})\n'
        f'  (at {place.x:.3f} {place.y:.3f} {place.rot})\n'
        f'  (path "/{SHEET_UUID}/{sym_uuid}")\n'
    )
    # Match either quoted ("REF**") or unquoted (REF**) reference forms.
    body_with_nets = re.sub(
        r'\(fp_text reference (?:"[^"]*"|\S+)',
        f'(fp_text reference "{refdes}"',
        body_with_nets,
        count=1,
    )
    return header + body_with_nets + "\n)"


# ---------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------
def main() -> int:
    OUT_DIR.mkdir(exist_ok=True)
    OUT_FP_DIR.parent.mkdir(parents=True, exist_ok=True)

    # Real copy of the footprint library — Quilter doesn't follow symlinks.
    if OUT_FP_DIR.is_symlink():
        OUT_FP_DIR.unlink()
    elif OUT_FP_DIR.exists():
        shutil.rmtree(OUT_FP_DIR)
    shutil.copytree(SRC_FP, OUT_FP_DIR)

    # Copy schematic, then round-trip it through kiutils so the output is
    # in canonical KiCad form, AND bump the version string. Quilter rejects
    # the KiCad-7.0.0 schematic format (20221206) with "version 7.0 and
    # newer required" — even though that IS 7.0. We bump to 20230121
    # (KiCad 7.0.5+ format), which is the newest version KiCad 7.0.11 can
    # still parse locally. If Quilter still rejects, bump to 20231120
    # (KiCad 8.0) and accept losing local readability.
    shutil.copy(SRC_SCH, OUT_SCH)
    try:
        from kiutils.schematic import Schematic  # type: ignore
        sch = Schematic.from_file(str(OUT_SCH))
        sch.version = "20230121"
        sch.generator = "eeschema"
        sch.to_file(str(OUT_SCH))
        print(f"copied schematic → {OUT_SCH.relative_to(ROOT)} "
              f"(canonicalised, version bumped to 20230121)")
    except ImportError:
        print(f"copied schematic → {OUT_SCH.relative_to(ROOT)}")
        print("  WARN: install kiutils (`pip install kiutils`) to canonicalise the schematic")
    except Exception as e:
        print(f"copied schematic → {OUT_SCH.relative_to(ROOT)}")
        print(f"  WARN: kiutils round-trip failed: {e}")

    # Write a fresh, minimal project file (avoid carrying user-modified
    # settings from the main project that may reference paths outside
    # this directory).
    # Note: Quilter rejects projects with min_clearance or min_track_width
    # of 0, so we set sensible non-zero defaults (0.15 mm = 6 mil — JLCPCB
    # 1-oz copper minimum).
    OUT_PRO.write_text('''{
  "board": {
    "design_settings": {
      "defaults": {},
      "diff_pair_dimensions": [],
      "drc_exclusions": [],
      "rules": {
        "min_clearance": 0.15,
        "min_track_width": 0.15,
        "min_connection": 0.15,
        "min_silk_clearance": 0.15,
        "min_copper_edge_clearance": 0.5,
        "min_hole_clearance": 0.25,
        "min_hole_to_hole": 0.25,
        "min_through_hole_diameter": 0.3,
        "min_via_annular_width": 0.1,
        "min_via_diameter": 0.5,
        "min_microvia_diameter": 0.2,
        "min_microvia_drill": 0.1,
        "min_text_height": 0.8,
        "min_text_thickness": 0.08,
        "min_resolved_spokes": 2,
        "max_error": 0.005
      },
      "track_widths": [],
      "via_dimensions": []
    }
  },
  "boards": [],
  "cvpcb": { "equivalence_files": [] },
  "libraries": { "pinned_footprint_libs": [], "pinned_symbol_libs": [] },
  "meta": { "filename": "cache6400.kicad_pro", "version": 1 },
  "net_settings": {
    "classes": [
      { "name": "Default", "clearance": 0.2, "track_width": 0.2,
        "via_diameter": 0.6, "via_drill": 0.3,
        "diff_pair_gap": 0.25, "diff_pair_width": 0.2,
        "diff_pair_via_gap": 0.25,
        "microvia_diameter": 0.3, "microvia_drill": 0.1,
        "line_style": 0,
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "wire_width": 6 }
    ],
    "meta": { "version": 3 },
    "net_colors": null,
    "netclass_assignments": null,
    "netclass_patterns": []
  },
  "pcbnew": { "page_layout_descr_file": "" },
  "schematic": { "legacy_lib_dir": "", "legacy_lib_list": [] },
  "sheets": [["''' + SHEET_UUID + '''", ""]],
  "text_variables": {}
}
''')
    print(f"wrote project    → {OUT_PRO.relative_to(ROOT)}")

    # Read connectivity
    data = yaml.safe_load(YAML_PATH.read_text())
    components = data["components"]
    nets = data["nets"]
    net_codes: dict[str, int] = {"": 0}
    for i, name in enumerate(nets.keys(), start=1):
        net_codes[name] = i

    per_comp: dict[str, dict[str, tuple[int, str]]] = {ref: {} for ref in components}
    for net_name, conns in nets.items():
        code = net_codes[net_name]
        for c in conns:
            if not isinstance(c, list) or len(c) < 2:
                continue
            ref, pin_ref = c[0], str(c[1])
            if ref == "GND" or ref not in components:
                continue
            part = components[ref].get("part", "")
            pmap = PIN_MAPS.get(part, {})
            if pin_ref.isdigit():
                pin_no = pin_ref
            elif pin_ref in pmap:
                pin_no = str(pmap[pin_ref])
            else:
                continue
            per_comp[ref][pin_no] = (code, net_name)

    # Render placed footprints
    fp_blocks: list[str] = []
    for p in PLACEMENTS:
        comp = components[p.refdes]
        fp_lib_name = comp["footprint"]
        fp_path = find_footprint_file(fp_lib_name)
        fp_text = fp_path.read_text()
        fp_blocks.append(rewrite_footprint(
            fp_text=fp_text,
            fp_lib_name=fp_lib_name,
            refdes=p.refdes,
            place=p,
            pin_to_net=per_comp[p.refdes],
        ))

    # Edge.Cuts (board outline) — single closed polygon with FOUR notches.
    # We emit ONE gr_poly so Quilter's parser sees a single, unambiguous
    # closed outline rather than 16 separate gr_line segments.
    OUTSIDE_NOTCH_W = 3.25
    bot_y = BOARD_H
    notch_top = bot_y - NOTCH_DEPTH

    centre_notches: list[float] = []
    cum = END_MARGIN - PITCH / 2
    for i, group in enumerate(GROUP_PINS):
        cum += group * PITCH
        if i < len(GROUP_PINS) - 1:
            centre_notches.append(cum + NOTCH_W / 2)
            cum += NOTCH_W

    # Walk the outline starting at the top-left after the bevel, going
    # CW around the polygon (in KiCad's Y-down screen frame).
    # Top corners are rounded with a 3 mm quarter-circle arc, approximated
    # by N straight segments.
    import math
    BEVEL = 3.0
    ARC_SEGS = 12   # segments per quarter-arc — looks smooth at this scale

    def arc_pts(cx: float, cy: float, r: float,
                theta_start: float, theta_end: float,
                segs: int) -> list[tuple[float, float]]:
        """Sample points on an arc from theta_start to theta_end (radians).
        Returns intermediate points only (excludes endpoints)."""
        out = []
        for i in range(1, segs):
            t = theta_start + i * (theta_end - theta_start) / segs
            out.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return out

    pts: list[tuple[float, float]] = []
    pts.append((BEVEL, 0.0))                        # top-left bevel end / top edge start
    pts.append((BOARD_W - BEVEL, 0.0))              # top edge / top-right bevel start
    # Top-right arc: centre at (BOARD_W - BEVEL, BEVEL), θ from -π/2 → 0
    pts += arc_pts(BOARD_W - BEVEL, BEVEL, BEVEL, -math.pi/2, 0, ARC_SEGS)
    pts.append((BOARD_W, BEVEL))                    # top-right bevel end / right side
    pts.append((BOARD_W, notch_top))                # right side down to notch
    pts.append((BOARD_W - OUTSIDE_NOTCH_W, notch_top))     # outside-right top
    pts.append((BOARD_W - OUTSIDE_NOTCH_W, bot_y))         # outside-right wall
    # Walk centre notches right-to-left along the bottom edge.
    for nx in reversed(centre_notches):
        nl, nr = nx - NOTCH_W / 2, nx + NOTCH_W / 2
        pts.append((nr, bot_y))
        pts.append((nr, notch_top))
        pts.append((nl, notch_top))
        pts.append((nl, bot_y))
    pts.append((OUTSIDE_NOTCH_W, bot_y))            # outside-left wall
    pts.append((OUTSIDE_NOTCH_W, notch_top))        # outside-left top
    pts.append((0.0, notch_top))                    # left side bottom (above outside notch)
    pts.append((0.0, BEVEL))                        # left side up to bevel start
    # Top-left arc: centre at (BEVEL, BEVEL), θ from π → 3π/2.
    # Sweep through the bottom-left quadrant of the centre — the arc
    # cuts INWARD into the (0,0) corner, leaving a convex rounded edge.
    pts += arc_pts(BEVEL, BEVEL, BEVEL, math.pi, 3*math.pi/2, ARC_SEGS)
    # closing point implicit: polygon closes back to first pt (BEVEL, 0).

    pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in pts)
    edge_cuts = [
        f'  (gr_poly (pts {pts_str}) '
        f'(stroke (width 0.05) (type solid)) (fill none) '
        f'(layer "Edge.Cuts") (tstamp {uuid.uuid4()}))'
    ]
    edge_lines = list(range(len(pts)))   # for the count summary

    net_decls = ['  (net 0 "")']
    for name, code in sorted(net_codes.items(), key=lambda kv: kv[1]):
        if code == 0:
            continue
        esc = name.replace('"', r'\"')
        net_decls.append(f'  (net {code} "{esc}")')

    # Assemble PCB.
    # Inner layer user-names set to "gnd" / "pwr" for Quilter to recognise.
    out: list[str] = []
    out.append('(kicad_pcb (version 20221018) (generator build_quilter_project.py)')
    out.append('  (general (thickness 1.6))')
    out.append('  (paper "A4")')
    out.append('  (title_block (title "Power Macintosh 6400 — 512KB L2 Cache (Quilter input)"))')
    out.append('  (layers')
    out.append('    (0 "F.Cu" signal)')
    out.append('    (1 "In1.Cu" power "gnd")')
    out.append('    (2 "In2.Cu" signal)')
    out.append('    (3 "In3.Cu" signal)')
    out.append('    (4 "In4.Cu" power "pwr")')
    out.append('    (31 "B.Cu" signal)')
    out.append('    (32 "B.Adhes" user "B.Adhesive")')
    out.append('    (33 "F.Adhes" user "F.Adhesive")')
    out.append('    (34 "B.Paste" user)')
    out.append('    (35 "F.Paste" user)')
    out.append('    (36 "B.SilkS" user "B.Silkscreen")')
    out.append('    (37 "F.SilkS" user "F.Silkscreen")')
    out.append('    (38 "B.Mask" user)')
    out.append('    (39 "F.Mask" user)')
    out.append('    (40 "Dwgs.User" user "User.Drawings")')
    out.append('    (41 "Cmts.User" user "User.Comments")')
    out.append('    (42 "Eco1.User" user "User.Eco1")')
    out.append('    (43 "Eco2.User" user "User.Eco2")')
    out.append('    (44 "Edge.Cuts" user)')
    out.append('    (45 "Margin" user)')
    out.append('    (46 "B.CrtYd" user "B.Courtyard")')
    out.append('    (47 "F.CrtYd" user "F.Courtyard")')
    out.append('    (48 "B.Fab" user)')
    out.append('    (49 "F.Fab" user)')
    out.append('  )')
    # Full stackup definition for JLCPCB 6-layer 1.6 mm (JLC061611-2116):
    #   F.Cu / prepreg / In1.Cu (gnd) / core / In2.Cu / prepreg / In3.Cu /
    #   core / In4.Cu (pwr) / prepreg / B.Cu
    # Outer copper 1 oz (0.035 mm), inner copper 0.5 oz (0.0152 mm).
    out.append('  (setup')
    out.append('    (stackup')
    out.append('      (layer "F.SilkS" (type "Top Silk Screen"))')
    out.append('      (layer "F.Paste" (type "Top Solder Paste"))')
    out.append('      (layer "F.Mask" (type "Top Solder Mask") (color "Purple") (thickness 0.01))')
    out.append('      (layer "F.Cu" (type "copper") (thickness 0.035))')
    out.append('      (layer "dielectric 1" (type "prepreg") (thickness 0.1) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))')
    out.append('      (layer "In1.Cu" (type "copper") (thickness 0.0152))')
    out.append('      (layer "dielectric 2" (type "core") (thickness 0.36) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))')
    out.append('      (layer "In2.Cu" (type "copper") (thickness 0.0152))')
    out.append('      (layer "dielectric 3" (type "prepreg") (thickness 0.4) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))')
    out.append('      (layer "In3.Cu" (type "copper") (thickness 0.0152))')
    out.append('      (layer "dielectric 4" (type "core") (thickness 0.36) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))')
    out.append('      (layer "In4.Cu" (type "copper") (thickness 0.0152))')
    out.append('      (layer "dielectric 5" (type "prepreg") (thickness 0.1) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))')
    out.append('      (layer "B.Cu" (type "copper") (thickness 0.035))')
    out.append('      (layer "B.Mask" (type "Bottom Solder Mask") (color "Purple") (thickness 0.01))')
    out.append('      (layer "B.SilkS" (type "Bottom Silk Screen"))')
    out.append('      (copper_finish "ENIG")')
    out.append('      (dielectric_constraints no)')
    out.append('    )')
    out.append('    (pad_to_mask_clearance 0)')
    out.append('  )')
    out.extend(net_decls)
    out.append("")
    for blk in fp_blocks:
        out.append("\n".join("  " + ln for ln in blk.splitlines()))
        out.append("")
    out.extend(edge_cuts)

    # ------------------------------------------------------------------
    # Silkscreen art — keep it small enough that Quilter still has room
    # to place components inside the outline without major collisions.
    # ------------------------------------------------------------------
    silk: list[str] = []

    def gr_text(text: str, x: float, y: float, layer: str,
                size: float = 1.5, thickness: float = 0.25,
                rot: int = 0, mirror: bool = False, italic: bool = False,
                face: str = "") -> str:
        m = " (justify mirror)" if mirror else ""
        it = " italic" if italic else ""
        # KiCad 7 supports `(face "FontName")` inside the font block; the
        # font is rendered to outlines at gerber-export time so the fab
        # house never needs to have it installed.
        face_attr = f' (face "{face}")' if face else ""
        return (
            f'  (gr_text "{text}" (at {x:.2f} {y:.2f} {rot}) (layer "{layer}") '
            f'(effects (font{face_attr} (size {size} {size}) (thickness {thickness}){it})'
            f'{m}) (tstamp {uuid.uuid4()}))'
        )

    def gr_line(x1: float, y1: float, x2: float, y2: float,
                layer: str, width: float = 0.15) -> str:
        return (
            f'  (gr_line (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) '
            f'(stroke (width {width}) (type solid)) (layer "{layer}") '
            f'(tstamp {uuid.uuid4()}))'
        )

    # FRONT silkscreen — title in the upper-left, REV mark upper-right,
    # signature in italic.
    # Press Start 2P is the classic 8-bit pixel font — pure 90s retro vibe.
    silk.append(gr_text("CACHE GOBLIN", 22, 4.0, "F.SilkS",
                        size=2.0, thickness=0.35, face="Press Start 2P"))
    silk.append(gr_text("512KB L2 / POWERPC 603e", 22, 7.0, "F.SilkS", size=1.0))
    # decorative double-line under the title
    silk.append(gr_line(2, 8.5, 46, 8.5, "F.SilkS"))
    silk.append(gr_line(2, 8.9, 46, 8.9, "F.SilkS"))

    # REV mark + warnings, upper-right. Right-justified-ish (anchor x=112,
    # text drawn left of the anchor). Sized small to fit comfortably in the
    # ~30mm wide corner, away from where Quilter will place components.
    silk.append(gr_text("REV A: MAY CONTAIN GOBLINS",
                        93, 3.8, "F.SilkS", size=0.9, thickness=0.18))
    silk.append(gr_text("IF SMOKE ESCAPES, CACHE IS EMPTY",
                        93, 5.5, "F.SilkS", size=0.9, thickness=0.18))
    # Designer signature in real cursive (Pacifico)
    silk.append(gr_text(DESIGNER_NAME, 100, 8.0, "F.SilkS",
                        size=1.6, thickness=0.22, face="Pacifico"))

    # Pin-1 marker (filled triangle on F.SilkS just above slot pin 1)
    p1x = END_MARGIN  # pin 1 absolute x
    silk.append(
        f'  (gr_poly (pts (xy {p1x-0.7:.2f} {BOARD_H-NOTCH_DEPTH-0.5:.2f}) '
        f'(xy {p1x+0.7:.2f} {BOARD_H-NOTCH_DEPTH-0.5:.2f}) '
        f'(xy {p1x:.2f} {BOARD_H-NOTCH_DEPTH-1.5:.2f})) '
        f'(stroke (width 0) (type default)) (fill solid) (layer "F.SilkS") '
        f'(tstamp {uuid.uuid4()}))'
    )
    silk.append(gr_text("1", p1x, BOARD_H-NOTCH_DEPTH-3.0, "F.SilkS", size=0.8))

    # BACK silkscreen — just the title.
    silk.append(gr_text("CACHE GOBLIN", BOARD_W/2, 12.0, "B.SilkS",
                        size=3.2, thickness=0.5, mirror=True,
                        face="Press Start 2P"))

    # Goblin face on B.SilkS, generated by build_goblin_silk.py.
    try:
        from goblin_polys import GOBLIN_POLYS  # type: ignore
        for poly in GOBLIN_POLYS:
            pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in poly)
            silk.append(
                f'  (gr_poly (pts {pts_str}) '
                f'(stroke (width 0.12) (type solid)) (fill none) '
                f'(layer "B.SilkS") (tstamp {uuid.uuid4()}))'
            )
        print(f"  goblin: {len(GOBLIN_POLYS)} polys, "
              f"{sum(len(p) for p in GOBLIN_POLYS)} vertices "
              f"(B.SilkS)")
    except ImportError:
        print("  WARN: goblin_polys.py missing — run build_goblin_silk.py")
    out.extend(silk)

    # ------------------------------------------------------------------
    # Inner-plane zone fills.
    # In1.Cu = GND plane, In4.Cu = +5V plane. Quilter flagged +5V as
    # "0/1 routed" without these — it didn't see the plane as a routing
    # target. The zone polygon is a rectangle inset 1 mm from the board
    # outline; KiCad clips the fill to the actual outline including
    # bevels and notches.
    # ------------------------------------------------------------------
    gnd_code = net_codes.get("GND")
    p5v_code = net_codes.get("+5V")
    INSET = 1.0
    zone_pts = (
        f"(xy {INSET} {INSET}) "
        f"(xy {BOARD_W - INSET} {INSET}) "
        f"(xy {BOARD_W - INSET} {BOARD_H - INSET}) "
        f"(xy {INSET} {BOARD_H - INSET})"
    )
    if gnd_code is not None:
        out.append(
            f'  (zone (net {gnd_code}) (net_name "GND") '
            f'(layer "In1.Cu") (tstamp {uuid.uuid4()}) (hatch edge 0.508)\n'
            '    (connect_pads (clearance 0.508))\n'
            '    (min_thickness 0.254)\n'
            '    (filled_areas_thickness no)\n'
            '    (fill yes (thermal_gap 0.508) (thermal_bridge_width 0.508))\n'
            f'    (polygon (pts {zone_pts}))\n'
            '  )'
        )
    if p5v_code is not None:
        out.append(
            f'  (zone (net {p5v_code}) (net_name "+5V") '
            f'(layer "In4.Cu") (tstamp {uuid.uuid4()}) (hatch edge 0.508)\n'
            '    (connect_pads (clearance 0.508))\n'
            '    (min_thickness 0.254)\n'
            '    (filled_areas_thickness no)\n'
            '    (fill yes (thermal_gap 0.508) (thermal_bridge_width 0.508))\n'
            f'    (polygon (pts {zone_pts}))\n'
            '  )'
        )

    out.append(')')

    OUT_PCB.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT_PCB.relative_to(ROOT)}")
    print(f"  components placed: {len(PLACEMENTS)} ({sum(1 for p in PLACEMENTS if p.locked)} locked)")
    print(f"  nets:              {len(net_codes) - 1}")
    print(f"  edge segments:     {len(edge_lines)}")
    print(f"  no traces (Quilter will route from scratch)")

    # Round-trip the PCB through KiCad's own writer to canonicalise the
    # S-expression formatting. Quilter's parser is stricter than KiCad's,
    # so KiCad-canonical output is the safest bet.
    try:
        import pcbnew
        b = pcbnew.LoadBoard(str(OUT_PCB))
        # Force a fresh build of connectivity so net codes are clean.
        b.BuildConnectivity()
        pcbnew.SaveBoard(str(OUT_PCB), b)
        print(f"  re-saved through pcbnew (canonical form)")
    except Exception as e:
        print(f"  WARN: pcbnew round-trip failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
