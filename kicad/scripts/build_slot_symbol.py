#!/usr/bin/env python3
"""
Generate a KiCad 7 symbol for the cache slot edge connector from
docs/pinout.csv. Run after every update to the pinout CSV.

CSV columns: pin,face,function,cpu_pin,notes
- 'face' is "front" or "back"
- 'function' becomes the pin name; empty -> "P<pin>"
- Pins with function in {GND, VCC, +5V, +3.3V} are emitted as power_in.
- Pin direction is inferred from function name; everything unknown is bidirectional.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "docs" / "pinout.csv"
OUT_PATH = ROOT / "kicad" / "symbols" / "cache_slot.kicad_sym"

POWER_NAMES = {"GND", "VCC", "+5V", "+3V3", "+3.3V", "VSS", "VDD"}
INPUT_NAMES = {
    "BCLK", "TS", "TT0", "TT1", "TT2", "TT3", "TT4", "TBST",
    "TSIZ0", "TSIZ1", "TSIZ2", "GBL", "AACK", "TEA", "DBB",
    "HRESET", "SRESET",
}


def pin_kind(name: str) -> str:
    n = name.upper().lstrip("~").rstrip("#")
    if n in POWER_NAMES:
        return "power_in"
    if n.startswith("A") and n[1:].isdigit():
        return "input"
    if n.startswith("D") and n[1:].isdigit():
        return "bidirectional"
    if n in INPUT_NAMES:
        return "input"
    if n in {"TA", "ARTRY"}:
        return "bidirectional"
    return "bidirectional"


def kicad_pin_name(name: str) -> str:
    """Convert FOO# to ~{FOO} for KiCad inversion bar."""
    if name.endswith("#"):
        return f"~{{{name[:-1]}}}"
    return name or "NC"


def emit_pin(pin_no: int, name: str, side: str, y: float) -> str:
    kind = pin_kind(name)
    knm = kicad_pin_name(name)
    if side == "left":
        x, ang = -25.4, 0
    else:
        x, ang = 25.4, 180
    return (
        f"      (pin {kind} line (at {x} {y:.2f} {ang}) (length 2.54)\n"
        f'        (name "{knm}" (effects (font (size 1.27 1.27))))\n'
        f'        (number "{pin_no}" (effects (font (size 1.27 1.27))))\n'
        f"      )"
    )


def main() -> int:
    if not CSV_PATH.exists():
        print(f"missing {CSV_PATH}", file=sys.stderr)
        return 1

    rows = []
    with CSV_PATH.open() as f:
        for row in csv.DictReader(f):
            if not row.get("pin"):
                continue
            rows.append(row)

    if not rows:
        print("pinout.csv is empty — fill it in first", file=sys.stderr)
        return 1

    rows.sort(key=lambda r: int(r["pin"]))
    n = len(rows)
    half = (n + 1) // 2
    pitch = 2.54
    height = pitch * (half + 1)

    body = []
    for r in rows:
        pin_no = int(r["pin"])
        name = (r.get("function") or "").strip() or f"P{pin_no}"
        if pin_no <= half:
            side = "left"
            y = pitch * (half // 2 - (pin_no - 1))
        else:
            side = "right"
            idx = pin_no - half - 1
            y = pitch * (half // 2 - idx)
        body.append(emit_pin(pin_no, name, side, y))

    out = [
        "(kicad_symbol_lib (version 20220914) (generator build_slot_symbol)",
        '  (symbol "CACHE_SLOT_PM6400" (in_bom yes) (on_board yes)',
        f'    (property "Reference" "J" (at 0 {height/2 + 5:.2f} 0)',
        "      (effects (font (size 1.27 1.27)))",
        "    )",
        f'    (property "Value" "CACHE_SLOT_PM6400" (at 0 {-height/2 - 5:.2f} 0)',
        "      (effects (font (size 1.27 1.27)))",
        "    )",
        '    (property "Footprint" "" (at 0 0 0)',
        "      (effects (font (size 1.27 1.27)) hide)",
        "    )",
        '    (property "Datasheet" "" (at 0 0 0)',
        "      (effects (font (size 1.27 1.27)) hide)",
        "    )",
        '    (symbol "CACHE_SLOT_PM6400_0_1"',
        f"      (rectangle (start -25.4 {height/2:.2f}) (end 25.4 {-height/2:.2f})",
        "        (stroke (width 0.254) (type default))",
        "        (fill (type background))",
        "      )",
        "    )",
        '    (symbol "CACHE_SLOT_PM6400_1_1"',
        *body,
        "    )",
        "  )",
        ")",
    ]

    OUT_PATH.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT_PATH} ({n} pins)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
