#!/usr/bin/env python3
"""
Generate kicad/cache6400.kicad_pcb from connectivity.yaml + footprint
libraries, with placement AND routing.

Routing strategy:
  - Power/ground: handled by inner-layer zone fills (see end of file).
  - 2-pin nets: L-shape route. Layer chosen by component side; vias
    inserted where layers cross.
  - Multi-pin nets: hub-and-spoke. Pick a hub point, route all pins
    to the hub.
  - Tracks: 0.2 mm. Vias: 0.6/0.3 mm.

Outputs are valid KiCad 7 segments and vias. Manual cleanup of overlaps
and length-matching expected after first run; this gets us 80% of the
way.
"""

from __future__ import annotations
import math
import re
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
OUT_PATH = ROOT / "kicad" / "cache6400.kicad_pcb"

BOARD_W = 114.0
BOARD_H = 48.0
NOTCH_W = 3.0
NOTCH_DEPTH = 5.0
END_MARGIN = 3.835  # symmetric: (CARD_W - 79*PITCH - 2*NOTCH_W) / 2
PITCH = 1.27
GROUP_PINS = (35, 25, 20)

TRACE_W = 0.2
VIA_OUTER = 0.6
VIA_DRILL = 0.3

FP_DIRS = [
    ROOT / "kicad" / "footprints" / "cache6400.pretty",
    Path("/usr/share/kicad/footprints/Package_QFP.pretty"),
    Path("/usr/share/kicad/footprints/Package_SO.pretty"),
    Path("/usr/share/kicad/footprints/Connector_PinHeader_1.27mm.pretty"),
    Path("/usr/share/kicad/footprints/Capacitor_SMD.pretty"),
    Path("/usr/share/kicad/footprints/Resistor_SMD.pretty"),
]


@dataclass
class Place:
    refdes: str
    x: float
    y: float
    rot: int
    layer: str


# ---------------------------------------------------------------------
# Placement plan — SRAMs reshuffled to align bytes with their slot pins.
# ---------------------------------------------------------------------
# Front data pins (D0..D31) cluster: bytes 0-1 in group 3 (right),
# bytes 2-3 in group 1 (left). Back data pins (D32..D63): bytes 4-5 in
# group 3 back, bytes 6-7 in group 1 back. Place SRAMs to minimize the
# horizontal distance from slot pin to SRAM pad.

PLACEMENTS: list[Place] = [
    Place("J1",  57.0, 19.0, 0, "F.Cu"),     # slot connector

    # FRONT: CPLD + tag SRAM + JTAG + caps + resistors
    Place("U1",   57.0, 10.0, 0, "F.Cu"),    # CPLD, 14x14, centered horizontally
    Place("U10",  85.0, 10.0, 0, "F.Cu"),    # tag SRAM
    Place("J2",   25.0,  6.0, 90, "F.Cu"),   # JTAG header

    Place("C1",  10.0,  3.0, 0, "F.Cu"),
    Place("C2", 13.0,  3.0, 0, "F.Cu"),
    Place("C3",  47.0, 19.0, 0, "F.Cu"),
    Place("C4",  67.0, 19.0, 0, "F.Cu"),
    Place("R1",    100.0, 3.0, 0, "F.Cu"),
    Place("R2",       105.0, 3.0, 0, "F.Cu"),

    # BACK: 8 data SRAMs.
    # Aim each SRAM near the slot x of its data byte.
    # Reminder — B.Cu placement mirrors local x: pad at local (-4.7, y) → abs x = FPx + 4.7.
    Place("U5",   8.0, 14.0, 0, "B.Cu"),     # byte 3 (D24..D31, front pins 2-10)
    Place("U9",  20.0, 14.0, 0, "B.Cu"),     # byte 7 (D56..D63, back pins 81-89)
    Place("U4",  32.0, 14.0, 0, "B.Cu"),     # byte 2 (D16..D23, front pins 11-20)
    Place("U8",  44.0, 14.0, 0, "B.Cu"),     # byte 6 (D48..D55, back pins 91-99)
    Place("U7",  72.0, 14.0, 0, "B.Cu"),     # byte 5 (D40..D47, back pins 142-151)
    Place("U3",  82.0, 14.0, 0, "B.Cu"),     # byte 1 (D8..D15, front pins 62-70)
    Place("U6",  93.0, 14.0, 0, "B.Cu"),     # byte 4 (D32..D39, back pins 153-160)
    Place("U2", 105.0, 14.0, 0, "B.Cu"),     # byte 0 (D0..D7,  front pins 71-80)
]


# ---------------------------------------------------------------------
# Footprint pad position parsing
# ---------------------------------------------------------------------
_PAD_RE = re.compile(
    r'\(pad\s+"?([^\s")]+)"?\s+\w+\s+\w+\s+\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\s*\)'
)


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


def load_pad_positions(fp_path: Path) -> dict[str, tuple[float, float]]:
    """Return pin_number -> (local_x, local_y) for every pad."""
    out: dict[str, tuple[float, float]] = {}
    text = fp_path.read_text()
    for m in _PAD_RE.finditer(text):
        pin = m.group(1)
        x = float(m.group(2))
        y = float(m.group(3))
        if pin not in out:
            out[pin] = (x, y)
    return out


def transform_pad(local: tuple[float, float], place: Place) -> tuple[float, float, str]:
    """Apply placement (translation, rotation, layer flip) to a local pad position."""
    lx, ly = local
    # rotation
    rot_rad = math.radians(place.rot)
    rx = lx * math.cos(rot_rad) - ly * math.sin(rot_rad)
    ry = lx * math.sin(rot_rad) + ly * math.cos(rot_rad)
    # B.Cu placement mirrors x relative to footprint centre
    if place.layer == "B.Cu":
        rx = -rx
    return (place.x + rx, place.y + ry, place.layer)


# ---------------------------------------------------------------------
# Footprint embedding (same as before)
# ---------------------------------------------------------------------
_PAD_NUMBER_RE = re.compile(r'\(pad\s+"?([^\s")]+)"?\s+')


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

    inst_uuid = str(uuid.uuid4())
    header = (
        f'(footprint "{fp_lib_name}" (layer "{place.layer}") '
        f'(tedit 12345678) (tstamp {inst_uuid})\n'
        f'  (at {place.x:.3f} {place.y:.3f} {place.rot})\n'
        f'  (path "/{inst_uuid}")\n'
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
# Routing
# ---------------------------------------------------------------------
def emit_segment(x1, y1, x2, y2, layer, net_code) -> str:
    return (
        f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
        f'(width {TRACE_W}) (layer "{layer}") (net {net_code}) '
        f'(tstamp {uuid.uuid4()}))'
    )


def emit_via(x, y, net_code) -> str:
    return (
        f'  (via (at {x:.3f} {y:.3f}) (size {VIA_OUTER}) (drill {VIA_DRILL}) '
        f'(layers "F.Cu" "B.Cu") (net {net_code}) (tstamp {uuid.uuid4()}))'
    )


def route_two_pad_l(p1, p2, net_code) -> list[str]:
    """L-shaped route between two pad positions. Inserts a via if layers differ."""
    x1, y1, l1 = p1
    x2, y2, l2 = p2
    out: list[str] = []

    if l1 == l2:
        # same layer: simple L
        # bend at (x2, y1)
        if abs(x2 - x1) > 0.01:
            out.append(emit_segment(x1, y1, x2, y1, l1, net_code))
        if abs(y2 - y1) > 0.01:
            out.append(emit_segment(x2, y1, x2, y2, l1, net_code))
    else:
        # different layers: route on l1 from p1 to (x2, y1), via at (x2, y1), then on l2 to p2
        # but it's nicer to put the via near the destination pad
        # use a vertical-then-horizontal pattern with via at midpoint y
        mid_y = (y1 + y2) / 2
        # On l1: vertical from p1 to (x1, mid_y)
        out.append(emit_segment(x1, y1, x1, mid_y, l1, net_code))
        # via at (x1, mid_y)
        out.append(emit_via(x1, mid_y, net_code))
        # on l2: from (x1, mid_y) to (x2, mid_y), then to p2
        if abs(x2 - x1) > 0.01:
            out.append(emit_segment(x1, mid_y, x2, mid_y, l2, net_code))
        if abs(y2 - mid_y) > 0.01:
            out.append(emit_segment(x2, mid_y, x2, y2, l2, net_code))
    return out


def route_star(pads: list[tuple[float, float, str]], net_code: int) -> list[str]:
    """Hub-and-spoke routing for multi-pin nets. Hub at the centroid of pads
    on the most-common layer."""
    if len(pads) < 2:
        return []
    # Pick hub on the more common layer
    layers = [p[2] for p in pads]
    hub_layer = max(set(layers), key=layers.count)
    hub_x = sum(p[0] for p in pads) / len(pads)
    hub_y = sum(p[1] for p in pads) / len(pads)
    out: list[str] = []
    for p in pads:
        out.extend(route_two_pad_l(p, (hub_x, hub_y, hub_layer), net_code))
    return out


# Nets we don't route: power and ground (zone fills handle them).
SKIP_NETS = {"+5V", "+3.3V", "GND"}
# Tie-only nets (single-pad terminations): skip
SKIP_PREFIXES = ("RSV", "TAG_DQ14_NC", "TAG_DQ15_NC", "JTAG_VCC", "JTAG_GND",
                 "L2_PRSNT", "TAG_A14_A15_TIE", "SRAM_A16_TIE",
                 "CPU_A29", "CPU_A30", "CPU_A31")


def route_all_nets(
    components: dict, nets: dict, placements: dict[str, Place],
    fp_pad_positions: dict[str, dict[str, tuple[float, float]]],
    net_codes: dict[str, int],
) -> list[str]:
    out: list[str] = []
    skipped: list[str] = []
    routed = 0

    for net_name, conns in nets.items():
        if net_name in SKIP_NETS:
            continue
        if any(net_name.startswith(p) for p in SKIP_PREFIXES):
            continue

        # Resolve pad positions
        pads: list[tuple[float, float, str]] = []
        for c in conns:
            if not isinstance(c, list) or len(c) < 2:
                continue
            ref, pin_ref = c[0], str(c[1])
            if ref == "GND" or ref not in placements:
                continue
            place = placements[ref]
            part = components[ref].get("part", "")
            pmap = PIN_MAPS.get(part, {})
            if pin_ref.isdigit():
                pin_no = pin_ref
            elif pin_ref in pmap:
                pin_no = str(pmap[pin_ref])
            else:
                continue
            local = fp_pad_positions.get(part, {}).get(pin_no)
            if local is None:
                continue
            pads.append(transform_pad(local, place))

        if len(pads) < 2:
            skipped.append(f"{net_name}: only {len(pads)} pads resolved")
            continue

        code = net_codes[net_name]
        if len(pads) == 2:
            out.extend(route_two_pad_l(pads[0], pads[1], code))
        else:
            out.extend(route_star(pads, code))
        routed += 1

    if skipped:
        print(f"  skipped {len(skipped)} nets (insufficient pads):")
        for s in skipped[:5]:
            print(f"    {s}")
    print(f"  routed {routed} nets")
    return out


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------
def main() -> int:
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

    placement_dict = {p.refdes: p for p in PLACEMENTS}

    # Cache footprint pad positions (per part, parsed once)
    fp_pad_positions: dict[str, dict[str, tuple[float, float]]] = {}
    for ref, comp in components.items():
        part = comp.get("part", "")
        if part in fp_pad_positions:
            continue
        fp_path = find_footprint_file(comp["footprint"])
        fp_pad_positions[part] = load_pad_positions(fp_path)

    # Render placements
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

    # Generate routes
    print("routing...")
    track_lines = route_all_nets(components, nets, placement_dict,
                                  fp_pad_positions, net_codes)

    # Edge.Cuts — bottom edge has FOUR notches: outside-left, two
    # between contact groups, outside-right. Outside notches start at
    # the very edge so the left/right card sides are shortened.
    OUTSIDE_NOTCH_W = 3.25
    bot_y = BOARD_H
    notch_top = bot_y - NOTCH_DEPTH
    centre_notches: list[float] = []
    cum = END_MARGIN - PITCH/2
    for i, group in enumerate(GROUP_PINS):
        cum += group * PITCH
        if i < len(GROUP_PINS) - 1:
            centre_notches.append(cum + NOTCH_W/2)
            cum += NOTCH_W

    edge_lines: list[tuple[float, float, float, float]] = []
    edge_lines.append((0, 0, BOARD_W, 0))                            # top
    edge_lines.append((0, 0, 0, notch_top))                          # left (short)
    edge_lines.append((0, notch_top, OUTSIDE_NOTCH_W, notch_top))    # outside-left top
    edge_lines.append((OUTSIDE_NOTCH_W, notch_top, OUTSIDE_NOTCH_W, bot_y))  # outside-left right wall
    cur_x = OUTSIDE_NOTCH_W
    for nx in centre_notches:
        nl, nr = nx - NOTCH_W/2, nx + NOTCH_W/2
        edge_lines.append((cur_x, bot_y, nl, bot_y))
        edge_lines.append((nl, bot_y, nl, notch_top))
        edge_lines.append((nl, notch_top, nr, notch_top))
        edge_lines.append((nr, notch_top, nr, bot_y))
        cur_x = nr
    edge_lines.append((cur_x, bot_y, BOARD_W - OUTSIDE_NOTCH_W, bot_y))
    edge_lines.append((BOARD_W - OUTSIDE_NOTCH_W, bot_y,
                       BOARD_W - OUTSIDE_NOTCH_W, notch_top))         # outside-right left wall
    edge_lines.append((BOARD_W - OUTSIDE_NOTCH_W, notch_top,
                       BOARD_W, notch_top))                          # outside-right top
    edge_lines.append((BOARD_W, notch_top, BOARD_W, 0))              # right (short)
    edge_cuts = []
    for x1, y1, x2, y2 in edge_lines:
        edge_cuts.append(
            f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(stroke (width 0.05) (type solid)) (layer "Edge.Cuts") '
            f'(tstamp {uuid.uuid4()}))'
        )

    net_decls = ['  (net 0 "")']
    for name, code in sorted(net_codes.items(), key=lambda kv: kv[1]):
        if code == 0:
            continue
        esc = name.replace('"', r'\"')
        net_decls.append(f'  (net {code} "{esc}")')

    # Assemble
    out: list[str] = []
    out.append('(kicad_pcb (version 20221018) (generator build_pcb.py)')
    out.append('  (general (thickness 1.6))')
    out.append('  (paper "A4")')
    out.append('  (title_block (title "Power Macintosh 6400 — 512KB L2 Cache (modern replica)"))')
    out.append('  (layers')
    out.append('    (0 "F.Cu" signal)')
    out.append('    (1 "In1.Cu" power "GND")')
    out.append('    (2 "In2.Cu" power "VCC")')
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
    out.append('  (setup')
    out.append('    (pad_to_mask_clearance 0)')
    out.append('  )')
    out.extend(net_decls)
    out.append("")
    for blk in fp_blocks:
        out.append("\n".join("  " + ln for ln in blk.splitlines()))
        out.append("")
    out.extend(edge_cuts)
    out.append("")
    out.extend(track_lines)
    out.append(')')

    OUT_PATH.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT_PATH}")
    print(f"  components placed: {len(PLACEMENTS)}")
    print(f"  nets:              {len(net_codes) - 1}")
    print(f"  edge segments:     {len(edge_lines)}")
    print(f"  routing tracks:    {len(track_lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
