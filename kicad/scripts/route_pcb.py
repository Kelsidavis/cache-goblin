#!/usr/bin/env python3
"""
Auto-route the PCB using Freerouting.

Pipeline:
  1. Load kicad/cache6400.kicad_pcb via pcbnew Python API
  2. Export Specctra DSN
  3. Run Freerouting (headless) to compute routes
  4. Import the resulting Specctra SES back into the board
  5. Save the routed PCB

Requires: kicad-pcbnew Python module (already present), Java, and the
freerouting jar at /tmp/freerouting.jar.
"""

from __future__ import annotations
import shutil
import subprocess
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[2]
PCB_PATH = ROOT / "kicad" / "cache6400.kicad_pcb"
DSN_PATH = ROOT / "kicad" / "cache6400.dsn"
SES_PATH = ROOT / "kicad" / "cache6400.ses"
FREEROUTING_JAR = Path("/tmp/freerouting.jar")


def main() -> int:
    if not PCB_PATH.exists():
        print(f"missing {PCB_PATH}", file=sys.stderr)
        return 1

    if not FREEROUTING_JAR.exists():
        print(f"missing {FREEROUTING_JAR}; download from "
              "https://github.com/freerouting/freerouting/releases",
              file=sys.stderr)
        return 1

    print(f"loading {PCB_PATH}")
    board = pcbnew.LoadBoard(str(PCB_PATH))

    print(f"exporting DSN to {DSN_PATH}")
    if not pcbnew.ExportSpecctraDSN(board, str(DSN_PATH)):
        print("DSN export failed", file=sys.stderr)
        return 1

    print("running freerouting (headless)")
    cmd = [
        "java",
        "-Djava.awt.headless=true",
        "-jar", str(FREEROUTING_JAR),
        "-de", str(DSN_PATH),
        "-do", str(SES_PATH),
        "-mp", "200",   # max passes
    ]
    print(" ", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    print("--- freerouting stdout (last 30 lines) ---")
    for line in result.stdout.splitlines()[-30:]:
        print(line)
    if result.returncode != 0:
        print("--- freerouting stderr ---")
        print(result.stderr[:5000])
        return 1

    if not SES_PATH.exists():
        print(f"freerouting did not produce {SES_PATH}", file=sys.stderr)
        return 1

    print(f"importing {SES_PATH} back into board")
    # Re-load board fresh in case freerouting modified anything
    board = pcbnew.LoadBoard(str(PCB_PATH))
    if not pcbnew.ImportSpecctraSES(board, str(SES_PATH)):
        print("SES import failed", file=sys.stderr)
        return 1

    # Backup the unrouted board, then save the routed one
    backup = PCB_PATH.with_suffix(".unrouted.kicad_pcb")
    if not backup.exists():
        shutil.copy(PCB_PATH, backup)
        print(f"backup saved to {backup}")

    pcbnew.SaveBoard(str(PCB_PATH), board)
    print(f"saved routed board to {PCB_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
