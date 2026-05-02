#!/usr/bin/env python3
"""
Generate kicad/cache6400.kicad_sch from connectivity.yaml.

Strategy: every component is placed on a flat A0 sheet with all of its
pins fanned out to global labels via short wire stubs. Connectivity is
expressed entirely through label-name matching — KiCad treats two
labels with the same name as the same net.

Approach is identical to what eeschema does internally for power
symbols. Visually noisy but electrically complete.
"""

from __future__ import annotations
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
OUT_PATH = ROOT / "kicad" / "cache6400.kicad_sch"

# Stable UUIDs so schematic and PCB stay linked across regenerations.
PROJECT_NS = uuid.UUID("11111111-2222-3333-4444-555555555555")
SHEET_UUID = str(uuid.uuid5(PROJECT_NS, "cache6400/sheet"))


def stable_uuid(kind: str, refdes: str) -> str:
    return str(uuid.uuid5(PROJECT_NS, f"{kind}:{refdes}"))

# All coordinates in mm. KiCad eeschema uses mm internally.
# Sheet: A0 portrait = 841 x 1189 mm.

GRID = 2.54     # standard KiCad schematic grid
PIN_LEN = 2.54  # length of every pin in symbol (the IN-BODY portion)
WIRE_LEN = 7.62 # how far the wire stub extends past the pin endpoint

PIN_PITCH = 2.54


def esc(s: str) -> str:
    return s.replace('"', r'\"')


# ---------------------------------------------------------------------
# Symbol generation: a generic rectangle with pins on left/right
# ---------------------------------------------------------------------

@dataclass
class GenSym:
    name: str
    ref_letter: str
    body_w: float
    body_h: float
    # pin_no -> (side, slot_index, pin_name)
    pins: dict[int, tuple[str, int, str]]

    def pin_local(self, pin_no: int) -> tuple[float, float, int]:
        """Local pin endpoint coords + rotation. Endpoint is the OUTSIDE
        end where wires attach; pin tip is on the body edge."""
        side, idx, _name = self.pins[pin_no]
        if side == "L":
            x = -self.body_w/2 - PIN_LEN
            y = self.body_h/2 - (idx + 0.5) * PIN_PITCH
            rot = 0          # pin tip extends right (into body)
        else:  # "R"
            x = self.body_w/2 + PIN_LEN
            y = self.body_h/2 - (idx + 0.5) * PIN_PITCH
            rot = 180        # pin tip extends left (into body)
        return (x, y, rot)


def make_sym(name: str, ref_letter: str, pin_map: dict[str, int],
             pin_count: int | None = None) -> GenSym:
    """Build a generic rectangle symbol from a pin map.
    Pins are assigned to left/right sides by pin number (low half = left).

    `pin_count` overrides the symbol's total pin count — use this when
    the package has more pins than the named-signal dict (NC pins). If
    omitted, defaults to max(pin_map.values()).
    """
    if pin_count is None:
        pin_count = max(pin_map.values()) if pin_map else 1
    n = pin_count
    half = (n + 1) // 2
    pins: dict[int, tuple[str, int, str]] = {}
    by_num: dict[int, str] = {}
    for nm, pn in pin_map.items():
        if pn not in by_num:  # first wins (handles aliases like VSS/GND)
            by_num[pn] = nm

    # Fill EVERY pin position 1..n; named pins get their signal name,
    # unnamed pins get "NC<n>" so the schematic and PCB pin counts match.
    for pn in range(1, n + 1):
        if pn in by_num:
            label = by_num[pn]
        else:
            label = f"NC{pn}"
        if pn <= half:
            pins[pn] = ("L", pn - 1, label)
        else:
            pins[pn] = ("R", pn - half - 1, label)

    body_w = 25.4
    body_h = max(half + 1, 4) * PIN_PITCH
    return GenSym(name=name, ref_letter=ref_letter, body_w=body_w,
                  body_h=body_h, pins=pins)


def emit_sym_def(s: GenSym) -> str:
    """Emit the (symbol "lib:NAME" ...) S-expression for embedding in lib_symbols."""
    rect_top    =  s.body_h / 2
    rect_bot    = -s.body_h / 2
    rect_left   = -s.body_w / 2
    rect_right  =  s.body_w / 2

    lines: list[str] = []
    lines.append(f'    (symbol "cache6400:{s.name}" (in_bom yes) (on_board yes)')
    lines.append(f'      (property "Reference" "{s.ref_letter}" '
                 f'(at 0 {rect_top + PIN_PITCH:.2f} 0)')
    lines.append('        (effects (font (size 1.27 1.27))))')
    lines.append(f'      (property "Value" "{esc(s.name)}" '
                 f'(at 0 {rect_bot - PIN_PITCH:.2f} 0)')
    lines.append('        (effects (font (size 1.27 1.27))))')
    lines.append('      (property "Footprint" "" (at 0 0 0)')
    lines.append('        (effects (font (size 1.27 1.27)) hide))')
    lines.append('      (property "Datasheet" "" (at 0 0 0)')
    lines.append('        (effects (font (size 1.27 1.27)) hide))')
    # Body rectangle
    lines.append(f'      (symbol "{s.name}_0_1"')
    lines.append(f'        (rectangle (start {rect_left:.2f} {rect_top:.2f}) '
                 f'(end {rect_right:.2f} {rect_bot:.2f})')
    lines.append('          (stroke (width 0.254) (type default))')
    lines.append('          (fill (type background))))')
    # Pins
    lines.append(f'      (symbol "{s.name}_1_1"')
    for pin_no, (side, idx, pin_name) in s.pins.items():
        x, y, rot = s.pin_local(pin_no)
        lines.append(f'        (pin bidirectional line (at {x:.2f} {y:.2f} {rot}) '
                     f'(length {PIN_LEN}) ')
        lines.append(f'          (name "{esc(pin_name)}" (effects (font (size 1.27 1.27))))')
        lines.append(f'          (number "{pin_no}" (effects (font (size 1.27 1.27)))))')
    lines.append('      ))')

    return "\n".join(lines)


# ---------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------
@dataclass
class Place:
    refdes: str
    part: str
    x: float
    y: float


# A0 sheet ~1189 x 841 mm. Lay out generously.
PLACEMENTS: list[Place] = [
    Place("J1",  "CACHE_SLOT_PM6400",  100,  500),
    Place("U1",  "ATF1508AS-7AU100",   400,  300),
    Place("U10", "IS61C6416-12T",      400,  600),
    Place("U2",  "IS61C1024AL-12K",    700,  100),
    Place("U3",  "IS61C1024AL-12K",    900,  100),
    Place("U4",  "IS61C1024AL-12K",   1100,  100),
    Place("U5",  "IS61C1024AL-12K",    700,  300),
    Place("U6",  "IS61C1024AL-12K",    900,  300),
    Place("U7",  "IS61C1024AL-12K",   1100,  300),
    Place("U8",  "IS61C1024AL-12K",    700,  500),
    Place("U9",  "IS61C1024AL-12K",    900,  500),
    Place("J2",  "Conn_2x05_Odd_Even", 700,  700),
    # Bottom row — must be spaced ≥ 50 mm apart to avoid pin-wire overlap
    # between adjacent components (body 25.4 + 2 × 7.62 wire stubs).
    Place("C1",  "10uF",         50,  750),
    Place("C2", "10uF",        110,  750),
    Place("C3",  "100nF",       170,  750),
    Place("C4",  "100nF",       230,  750),
    Place("R1",    "0R",          290,  750),
    Place("R2",       "0R",          350,  750),
    # Diagnostic LEDs + their current-limit resistors
    Place("D1",  "LED_GREEN",      410,  750),
    Place("D2",  "LED_GREEN",      470,  750),
    Place("D3",  "LED_YELLOW",     530,  750),
    Place("D4",  "LED_RED",        590,  750),
    Place("R3",  "330R",           650,  750),
    Place("R4",  "330R",           710,  750),
    Place("R5",  "330R",           770,  750),
    Place("R6",  "330R",           830,  750),
]


# ---------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------
def main() -> int:
    data = yaml.safe_load(YAML_PATH.read_text())
    components = data["components"]
    nets = data["nets"]

    # pin lookup: (refdes, pin_no_str | pin_name) -> net name
    pin_to_net: dict[tuple[str, str], str] = {}
    for net_name, conns in nets.items():
        for c in conns:
            if isinstance(c, list) and len(c) >= 2:
                pin_to_net[(c[0], str(c[1]))] = net_name

    # Total pin count per package — must match the PCB footprint exactly,
    # otherwise Quilter reports "Pin count mismatch detected". Pins not
    # named in PIN_MAPS get auto-filled as NC<n>.
    PACKAGE_PINS = {
        "CACHE_SLOT_PM6400":  160,
        "ATF1508AS-7AU100":   100,
        "IS61C1024AL-12K":     32,
        "IS61C6416-12T":       44,
        "Conn_2x05_Odd_Even":  10,
        "10uF":                 2,
        "100nF":                2,
        "0R":                   2,
        "330R":                 2,
        "LED_GREEN":            2,
        "LED_YELLOW":           2,
        "LED_RED":              2,
    }

    # Build a unique symbol for each part we use
    syms: dict[str, GenSym] = {}
    for p in PLACEMENTS:
        if p.part in syms:
            continue
        ref_letter = ("J" if p.part.startswith(("CACHE_SLOT", "Conn_"))
                      else "C" if p.part in ("10uF", "100nF")
                      else "R" if p.part in ("0R", "330R")
                      else "D" if p.part.startswith("LED_")
                      else "U")
        syms[p.part] = make_sym(p.part, ref_letter, PIN_MAPS[p.part],
                                pin_count=PACKAGE_PINS[p.part])

    # Emit symbol definitions
    sym_defs = "\n".join(emit_sym_def(s) for s in syms.values())

    # Emit placements + labels + wire stubs
    sheet_uuid = SHEET_UUID
    blocks: list[str] = []
    wires: list[str] = []
    labels: list[str] = []
    n_labels = 0

    for p in PLACEMENTS:
        sym = syms[p.part]
        comp_def = components.get(p.refdes, {})
        value = comp_def.get("part", p.part)
        footprint = comp_def.get("footprint", "")
        sym_uuid = stable_uuid("symbol", p.refdes)

        # Pin instance entries — one per pin on the symbol
        pin_entries = "\n".join(
            f'    (pin "{pin_no}" (uuid {uuid.uuid4()}))'
            for pin_no in sym.pins
        )

        rect_top = sym.body_h / 2
        rect_bot = -sym.body_h / 2

        blocks.append(f'''  (symbol (lib_id "cache6400:{p.part}") (at {p.x:.2f} {p.y:.2f} 0) (unit 1)
    (in_bom yes) (on_board yes) (fields_autoplaced)
    (uuid {sym_uuid})
    (property "Reference" "{p.refdes}" (at {p.x:.2f} {p.y - rect_top - 5:.2f} 0)
      (effects (font (size 1.27 1.27))))
    (property "Value" "{esc(value)}" (at {p.x:.2f} {p.y - rect_bot + 5:.2f} 0)
      (effects (font (size 1.27 1.27))))
    (property "Footprint" "{esc(footprint)}" (at {p.x:.2f} {p.y:.2f} 0)
      (effects (font (size 1.27 1.27)) hide))
{pin_entries}
    (instances
      (project "cache6400"
        (path "/{sheet_uuid}" (reference "{p.refdes}") (unit 1))))
  )''')

        # Build symbol-instance pin map: pin_number -> signal_name (used
        # for net-name lookup in the YAML)
        pmap = PIN_MAPS[p.part]
        pin_to_signame = {pn: nm for nm, pn in pmap.items()}

        # For each pin on the placed symbol: place a wire stub + global label
        for pin_no in sym.pins:
            local_x, local_y, pin_rot = sym.pin_local(pin_no)
            # Symbol-library Y is positive-up; schematic Y is positive-down.
            # KiCad negates Y when placing a symbol — we must do the same to
            # land labels at the correct absolute coords.
            abs_x = p.x + local_x
            abs_y = p.y - local_y

            # Wire goes AWAY from body
            if pin_rot == 0:    # pin extends right (into body); wire goes LEFT
                lab_x = abs_x - WIRE_LEN
                lab_rot = 180   # label text goes left
                lab_justify = "right"
            else:               # pin extends left (into body); wire goes RIGHT
                lab_x = abs_x + WIRE_LEN
                lab_rot = 0
                lab_justify = "left"
            lab_y = abs_y

            # Find the net name for this pin
            sig_name = pin_to_signame.get(pin_no, "")
            net_name = (
                pin_to_net.get((p.refdes, str(pin_no))) or
                pin_to_net.get((p.refdes, sig_name))
            )
            if not net_name:
                # Pin is not connected (e.g. RSV, NC) — skip
                continue

            wires.append(f'''  (wire (pts (xy {abs_x:.2f} {abs_y:.2f}) (xy {lab_x:.2f} {lab_y:.2f}))
    (stroke (width 0) (type default)) (uuid {uuid.uuid4()}))''')
            labels.append(f'''  (global_label "{esc(net_name)}" (shape input) (at {lab_x:.2f} {lab_y:.2f} {lab_rot}) (fields_autoplaced)
    (effects (font (size 1.27 1.27)) (justify {lab_justify}))
    (uuid {uuid.uuid4()}))''')
            n_labels += 1

    out = f'''(kicad_sch (version 20221206) (generator "build_schematic.py")
  (uuid {sheet_uuid})
  (paper "A0")
  (title_block
    (title "Power Macintosh 6400 — 512KB L2 Cache (modern replica)")
    (rev "0.1")
    (company "cache6400"))
  (lib_symbols
{sym_defs}
  )
{chr(10).join(blocks)}
{chr(10).join(wires)}
{chr(10).join(labels)}
  (sheet_instances
    (path "/" (page "1")))
  (symbol_instances
  )
)
'''
    OUT_PATH.write_text(out)
    print(f"wrote {OUT_PATH}")
    print(f"  components placed: {len(PLACEMENTS)}")
    print(f"  global labels:     {n_labels}")
    print(f"  wires:             {len(wires)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
