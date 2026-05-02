#!/usr/bin/env python3
"""
Generate a KiCad-format netlist (.net) directly from connectivity.yaml.

Output: kicad/cache6400.net — can be imported into pcbnew (PCB editor)
to begin layout without needing a schematic. Pin numbers come from the
JEDEC pin maps embedded in build_schematic.py (shared module).
"""

from __future__ import annotations
import sys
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
OUT_PATH = ROOT / "kicad" / "cache6400.net"


def main() -> int:
    data = yaml.safe_load(YAML_PATH.read_text())
    components = data["components"]
    nets = data["nets"]

    # ------------------------------------------------------------------
    # Build (refdes, pin_no) map from YAML, resolving pin names → numbers
    # ------------------------------------------------------------------
    # nets are keyed by net_name → list of [refdes, pin_name|number]
    # We translate pin names into numbers using PIN_MAPS by part type.

    refdes_to_part: dict[str, str] = {
        ref: comp.get("part", "") for ref, comp in components.items()
    }

    # net_code → (name, list of (ref, pin_no, pin_name))
    netlist: list[tuple[str, list[tuple[str, str, str]]]] = []
    errors: list[str] = []

    for net_name, conns in nets.items():
        nodes: list[tuple[str, str, str]] = []
        for c in conns:
            if isinstance(c, str):
                # implicit GND/VCC tie reference (e.g. "GND" or "+5V")
                # We could merge here, but it's simpler to leave such
                # entries as documentation only.
                continue
            if not isinstance(c, list) or len(c) < 2:
                continue
            ref, pin_ref = c[0], str(c[1])

            if ref == "GND":
                # references like [GND] are tied to the GND net (which
                # already lists this connection at the GND net itself).
                continue

            part = refdes_to_part.get(ref)
            pin_map = PIN_MAPS.get(part, {})

            # is pin_ref already a number?
            if pin_ref.isdigit():
                pin_no = pin_ref
                pin_name = next(
                    (k for k, v in pin_map.items() if str(v) == pin_ref),
                    pin_ref,
                )
            else:
                # name → number
                if pin_ref not in pin_map:
                    errors.append(
                        f"  net {net_name}: {ref} ({part}) has no pin '{pin_ref}'"
                    )
                    continue
                pin_no = str(pin_map[pin_ref])
                pin_name = pin_ref
            nodes.append((ref, pin_no, pin_name))
        if nodes:
            netlist.append((net_name, nodes))

    if errors:
        print("ERRORS:", file=sys.stderr)
        for e in errors:
            print(e, file=sys.stderr)
        # Continue anyway — produce a partial netlist for inspection.

    # ------------------------------------------------------------------
    # Emit KiCad netlist format
    # ------------------------------------------------------------------
    out = ['(export (version "E")']
    out.append('  (design')
    out.append('    (source "cache6400.yaml")')
    out.append('    (tool "build_netlist.py"))')
    out.append('  (components')
    for ref, comp in sorted(components.items()):
        part = comp.get("part", "")
        footprint = comp.get("footprint", "")
        desc = comp.get("desc", "")
        out.append(f'    (comp (ref "{ref}")')
        out.append(f'      (value "{part}")')
        out.append(f'      (footprint "{footprint}")')
        if desc:
            out.append(f'      (description "{desc}"))')
        else:
            out.append("      )")
    out.append('  )')
    out.append('  (libparts)')
    out.append('  (libraries)')
    out.append('  (nets')
    for code, (name, nodes) in enumerate(netlist, start=1):
        out.append(f'    (net (code "{code}") (name "{name}")')
        for ref, pin_no, pin_name in nodes:
            out.append(
                f'      (node (ref "{ref}") (pin "{pin_no}") '
                f'(pinfunction "{pin_name}") (pintype "passive"))'
            )
        out.append('    )')
    out.append('  )')
    out.append(')')

    OUT_PATH.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT_PATH}")
    print(f"  components: {len(components)}")
    print(f"  nets:       {len(netlist)}")
    print(f"  errors:     {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
