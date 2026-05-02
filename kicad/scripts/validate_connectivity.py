#!/usr/bin/env python3
"""
Validate connectivity.yaml:
  - every J1 slot pin (1..160) is assigned to exactly one net
  - every component appears in `components` if it appears in `nets`
  - no duplicate (component, pin) tuples across nets
  - print summary
"""

from __future__ import annotations
import sys
from pathlib import Path
from collections import defaultdict

try:
    import yaml
except ImportError:
    print("apt install python3-yaml  OR  pip install pyyaml", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[2]
YAML_PATH = ROOT / "docs" / "connectivity.yaml"


def main() -> int:
    data = yaml.safe_load(YAML_PATH.read_text())
    components = data.get("components", {})
    nets = data.get("nets", {})

    # collect every (refdes, pin) across all nets
    seen: dict[tuple[str, str], list[str]] = defaultdict(list)
    j1_pins: set[str] = set()
    refdes_in_nets: set[str] = set()

    for net_name, conns in nets.items():
        for c in conns:
            if isinstance(c, str):
                continue  # implicit GND/VCC tie reference
            if not isinstance(c, list) or len(c) < 2:
                continue
            ref, pin = c[0], str(c[1])
            seen[(ref, pin)].append(net_name)
            refdes_in_nets.add(ref)
            if ref == "J1":
                j1_pins.add(pin)

    errors: list[str] = []

    # 1. duplicate (ref, pin)
    for (ref, pin), nets_list in seen.items():
        if len(nets_list) > 1:
            errors.append(
                f"  duplicate: {ref}.{pin} appears in nets: {', '.join(nets_list)}"
            )

    # 2. all 160 J1 pins covered
    # Slot pins 53, 105, 136 are "Reserved — do not connect" per the
    # Apple Performa 6400 Developer Note Table 4-6. They're intentionally
    # absent from any net.
    NC_SLOT_PINS = {"53", "105", "136"}
    expected = {str(i) for i in range(1, 161)} - NC_SLOT_PINS
    missing = sorted(expected - j1_pins, key=int)
    extra = sorted(j1_pins - expected - NC_SLOT_PINS, key=lambda x: int(x))
    if missing:
        errors.append(f"  J1 missing pins: {missing}")
    if extra:
        errors.append(f"  J1 extra pins (not 1..160): {extra}")

    # 3. components referenced in nets but not declared
    declared = set(components.keys()) | {"GND"}
    undeclared = refdes_in_nets - declared
    if undeclared:
        errors.append(f"  components used in nets but not declared: {sorted(undeclared)}")

    # summary
    print(f"Components declared: {len(components)}")
    print(f"Nets declared:       {len(nets)}")
    print(f"Total connections:   {sum(len(v) for v in seen.values())}")
    print(f"J1 pins covered:     {len(j1_pins)} / 160")
    if errors:
        print("\nERRORS:")
        for e in errors:
            print(e)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
