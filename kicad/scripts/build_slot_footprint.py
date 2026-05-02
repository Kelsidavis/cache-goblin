#!/usr/bin/env python3
"""
Generate kicad/footprints/cache6400.pretty/CACHE_SLOT_PM6400.kicad_mod —
the card-edge gold-finger footprint for the 160-pin Apple cache DIMM.

This is the CARD side (the gold fingers on our PCB), not the socket on
the motherboard.

Default dimensions are educated guesses; verify against the original
IDT7MP6071 with a caliper:

  REQUIRED MEASUREMENTS (~5 min with calipers):

  1. Total card width  (long edge):              CARD_WIDTH
  2. Total card height (short edge):             CARD_HEIGHT
  3. Pin pitch — distance between adjacent
     gold-finger centerlines:                    PITCH
  4. Notch positions — distance from leftmost
     contact to start of each notch:             NOTCH1_START, NOTCH2_START
  5. Notch width (gap between contact groups):   NOTCH_WIDTH
  6. Notch depth (how far it cuts into card):    NOTCH_DEPTH
  7. Gold-finger length (perpendicular to edge): PAD_LEN

Update the constants below and re-run.
"""

from __future__ import annotations
from pathlib import Path
import time

# ---------------------------------------------------------------------
# DIMENSIONS — MEASURE AND UPDATE
# ---------------------------------------------------------------------

PITCH        = 1.27   # mm (0.050") — COASt standard
PAD_WIDTH    = 0.762  # 60% of pitch
PAD_LEN      = 4.0    # mm — measured

CARD_WIDTH   = 114.0  # mm — measured
CARD_HEIGHT  = 48.0   # mm — measured + 10 mm chassis clearance

# Pin grouping (per dev note + TinkerDifferent: 35-25-20)
GROUP_PINS   = (35, 25, 20)
# With CARD_WIDTH=114, PITCH=1.27, contacts span 80 * 1.27 = 101.6 mm.
# Leftover = 114 - 101.6 = 12.4 mm split between 2 notches + 2 end margins.
# Pick NOTCH_WIDTH=3.0 → END_MARGIN = (12.4 - 6)/2 = 3.2 mm.
NOTCH_WIDTH  = 3.0    # mm — assumed (verify by measuring notch gap)
NOTCH_DEPTH  = 5.0    # mm — measured
END_MARGIN   = 3.835  # derived: (CARD_WIDTH - 79*PITCH - 2*NOTCH_W) / 2 — symmetric

# ---------------------------------------------------------------------
# Pin numbering
# ---------------------------------------------------------------------
# Convention (per Apple dev note Table 4-6):
#   Pin 1 is at the leftmost contact on the FRONT face.
#   Pins 1..80 on FRONT (component side), 81..160 on BACK.
#   Pin 81 is at the leftmost contact on the BACK face (mirroring pin 1).
#
# When the card is plugged into the motherboard, pin 1 enters first
# at the keyed end. Front face is the side with the controller IC.

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "kicad" / "footprints" / "cache6400.pretty"
OUT_PATH = OUT_DIR / "CACHE_SLOT_PM6400.kicad_mod"


def calc_pin_xs() -> list[float]:
    """Return the x-coordinate (relative to card centre) of pins 1..80
    on the front face. Pins are at the bottom edge of the card."""
    xs: list[float] = []
    pin_idx = 0  # 0..79
    cur_x = -CARD_WIDTH/2 + END_MARGIN
    for group_size in GROUP_PINS:
        for _ in range(group_size):
            xs.append(cur_x)
            cur_x += PITCH
            pin_idx += 1
        # if not the last group, advance past the notch
        if pin_idx < 80:
            cur_x += NOTCH_WIDTH - PITCH  # we already added one PITCH past the last contact
            cur_x += PITCH  # space the first pin of next group away from the notch by one pitch
    return xs


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    pin_xs = calc_pin_xs()
    if len(pin_xs) != 80:
        raise RuntimeError(f"expected 80 pins, got {len(pin_xs)}")

    # Pad y: centered such that the bottom of the pad is exactly at the
    # bottom edge of the card (where it makes contact with the socket).
    # Origin is the centre of the card.
    bottom_edge_y = CARD_HEIGHT / 2
    pad_centre_y = bottom_edge_y - PAD_LEN/2
    # x positions are already centred in calc_pin_xs.

    out: list[str] = []
    out.append('(footprint "CACHE_SLOT_PM6400" (version 20221018) (generator build_slot_footprint)')
    out.append('  (layer "F.Cu")')
    out.append(f'  (tedit {int(time.time()):08X})')
    out.append('  (descr "Apple 160-pin cache DIMM, card edge (gold fingers). 35-25-20 keying.")')
    out.append('  (tags "cache dimm apple 160-pin powermac")')
    out.append('  (attr exclude_from_pos_files)')
    out.append('  (fp_text reference "J**" (at 0 -%.2f) (layer "F.SilkS")' % (CARD_HEIGHT/2 + 1))
    out.append('    (effects (font (size 1 1) (thickness 0.15)))')
    out.append('    (tstamp 11111111-1111-1111-1111-111111111111)')
    out.append('  )')
    out.append('  (fp_text value "CACHE_SLOT_PM6400" (at 0 -%.2f) (layer "F.Fab")' % (CARD_HEIGHT/2 - 1))
    out.append('    (effects (font (size 1 1) (thickness 0.15)))')
    out.append('    (tstamp 22222222-2222-2222-2222-222222222222)')
    out.append('  )')

    # Front-face pads (1..80) on F.Cu / F.Mask
    for i in range(80):
        x = pin_xs[i]
        pad_no = i + 1
        out.append(
            f'  (pad "{pad_no}" smd rect (at {x:.4f} {pad_centre_y:.4f}) '
            f'(size {PAD_WIDTH:.4f} {PAD_LEN:.4f}) '
            f'(layers "F.Cu" "F.Mask"))'
        )
    # Back-face pads (81..160) on B.Cu / B.Mask, mirrored
    for i in range(80):
        x = pin_xs[i]
        pad_no = i + 81
        out.append(
            f'  (pad "{pad_no}" smd rect (at {x:.4f} {pad_centre_y:.4f}) '
            f'(size {PAD_WIDTH:.4f} {PAD_LEN:.4f}) '
            f'(layers "B.Cu" "B.Mask"))'
        )

    # NOTE: Edge.Cuts (board outline) is not emitted here. The slot
    # footprint is concerned with the gold-finger pads only; the PCB
    # outline (with notches) is drawn at board-assembly time by
    # build_pcb.py. This avoids double-stacking the outline geometry.
    edge_lines = []  # placeholder so the rest of the function works
    notch_centres = []
    half_w = CARD_WIDTH / 2
    half_h = CARD_HEIGHT / 2
    half_w = CARD_WIDTH / 2
    half_h = CARD_HEIGHT / 2
    notch_centres = []
    cum_pins = 0
    cur_x = -half_w + END_MARGIN
    for i, group in enumerate(GROUP_PINS):
        cum_pins += group
        if i < len(GROUP_PINS) - 1:
            # last contact of this group
            last_x = cur_x + (group - 1) * PITCH
            # advance to first contact of next group
            cur_x = last_x + PITCH + NOTCH_WIDTH
            notch_centres.append((last_x + cur_x) / 2)
            cur_x += 0  # cur_x is now the first pin of next group; for next iter
            # adjust: cur_x for next iteration starts at first pin of next group
            # but in calc_pin_xs we did `cur_x += NOTCH_WIDTH - PITCH; cur_x += PITCH`
            # Simpler: notch centre is at the midpoint between last pin of this
            # group and first pin of next group.
        # roll the cur_x forward as if continuing
        cur_x = (-half_w + END_MARGIN
                 + sum(GROUP_PINS[:i+1]) * PITCH
                 + sum(NOTCH_WIDTH for _ in range(i+1)))

    # The above is fiddly — use a simpler computation:
    notch_centres = []
    pin_idx = 0
    cum_x = -half_w + END_MARGIN
    for i, group in enumerate(GROUP_PINS):
        if i > 0:
            # notch centre is at cum_x - NOTCH_WIDTH/2 (we added NOTCH_WIDTH
            # to cum_x at end of last loop iteration's "advance past notch")
            notch_centres.append(cum_x - NOTCH_WIDTH / 2 - PITCH / 2)
        # advance through this group's contacts
        cum_x += group * PITCH
        # advance past notch (if not last group)
        if i < len(GROUP_PINS) - 1:
            cum_x += NOTCH_WIDTH

    # Edge.Cuts intentionally omitted — see note above.

    # Silkscreen border on Front and Back side, just inside the card outline
    silk_offset = 0.5
    silk_corners = [
        (-half_w + silk_offset, -half_h + silk_offset, half_w - silk_offset, -half_h + silk_offset),
        (-half_w + silk_offset, -half_h + silk_offset, -half_w + silk_offset, half_h - silk_offset - NOTCH_DEPTH - 0.5),
        (half_w - silk_offset, -half_h + silk_offset, half_w - silk_offset, half_h - silk_offset - NOTCH_DEPTH - 0.5),
    ]
    for x1, y1, x2, y2 in silk_corners:
        out.append(
            f'  (fp_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(layer "F.SilkS") (width 0.12) '
            f'(tstamp {next_tstamp()}))'
        )
        out.append(
            f'  (fp_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(layer "B.SilkS") (width 0.12) '
            f'(tstamp {next_tstamp()}))'
        )

    # Pin 1 marker — small triangle near pin 1 on F.SilkS
    p1x = pin_xs[0]
    p1y_top = pad_centre_y - PAD_LEN/2 - 0.5
    out.append(
        f'  (fp_poly (pts (xy {p1x-0.5:.2f} {p1y_top:.2f}) '
        f'(xy {p1x+0.5:.2f} {p1y_top:.2f}) '
        f'(xy {p1x:.2f} {p1y_top-0.7:.2f})) '
        f'(layer "F.SilkS") (width 0) (fill solid) '
        f'(tstamp {next_tstamp()}))'
    )

    out.append(')')

    OUT_PATH.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT_PATH}")
    print(f"  pads:        160 ({len(pin_xs)} per side × 2)")
    print(f"  card outline: {CARD_WIDTH:.1f} × {CARD_HEIGHT:.1f} mm")
    print(f"  pin pitch:    {PITCH} mm")
    print(f"  pad size:     {PAD_WIDTH:.3f} × {PAD_LEN:.1f} mm")
    return 0


_tstamp_counter = 0
def next_tstamp() -> str:
    global _tstamp_counter
    _tstamp_counter += 1
    return f"{_tstamp_counter:08x}-0000-0000-0000-000000000000"


if __name__ == "__main__":
    raise SystemExit(main())
