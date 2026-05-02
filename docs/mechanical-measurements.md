# Mechanical Measurements — verify slot footprint dimensions

The Apple cache DIMM mechanical envelope was never published. The
generated footprint uses educated-guess defaults; before sending the
PCB to fabrication you need to confirm them on your IDT7MP6071 with
calipers.

## What to measure

```
                 NOTCH 1                    NOTCH 2
       ┌──────────────────┐           ┌──────────────┐
       │                  │           │              │
       ▼                  ▼           ▼              ▼
   ╔══════════════════════════════════════════════════════════╗
   ║  ┃ ┃ ┃ ┃ … 35 contacts … ┃ ┃     ┃ ┃ … 25 …  ┃ ┃    ┃ … 20 ┃ ║
   ║  ─────────────────────────       ───────────────       ─────  ║
   ║                                                                ║
   ║   chip side (front face shown)                                 ║
   ║                                                                ║
   ╚════════════════════════════════════════════════════════════════╝
   ◄────────────────────── CARD_WIDTH ───────────────────────────►
                                                              ▲
                                                              │ CARD_HEIGHT
                                                              ▼
   ◄─►◄─►
    PITCH  (measure between TWO ADJACENT contact centerlines)

   ◄──►
    PAD_LEN  (perpendicular to edge — how far each gold finger
              extends up into the card)
```

### Required values

| Variable      | What to measure                                       | Status / value |
|---------------|-------------------------------------------------------|----------------|
| `CARD_WIDTH`  | Long edge of the card, tip to tip.                    | **114.0 mm** ✓ measured |
| `CARD_HEIGHT` | Short edge.                                           | **38.0 mm** ✓ measured (can be increased up to ~48 mm if layout needs more room — confirmed clearance in chassis) |
| `NOTCH_DEPTH` | How deep each keying notch cuts into the card.        | **5.0 mm** ✓ measured |
| `PAD_LEN`     | Length of one gold finger from card edge inward.      | **4.0 mm** ✓ measured |
| `PITCH`       | Centre-to-centre distance between two adjacent gold fingers. Easiest: measure 10 fingers, divide by 9. | **1.27 mm** ✓ same as 168-pin EDO RAM in the same machine |
| `NOTCH_WIDTH` | Width of each keying notch.                           | **3.0 mm** ✓ measured |
| `PAD_WIDTH`   | Width of one gold finger.                             | 0.762 mm — assumed (60% of pitch) |
| `END_MARGIN`  | Distance from the card's left or right edge to the centre of the leftmost or rightmost gold finger. | 3.2 mm — derived (114 − 80·1.27 − 2·3) / 2 |

Geometry is now self-consistent: 80 × 1.27 mm contacts + 2 × 3 mm notches
+ 2 × 3.2 mm end margins = 114.0 mm. Match exact.

The notches sit between contacts 35/36 (Notch 1) and 60/61 (Notch 2).
Verify the count by examining the original — the dev note's pinout
table is divided into 35-25-20 groups, so the contact groups are
unambiguous.

## How to measure pitch reliably

Calipers can struggle on a 1.27 mm gap. Better technique:

1. Set caliper jaws to span **10 contacts** (from the leftmost edge of
   contact 1 to the leftmost edge of contact 11).
2. Read the value, divide by 10. That's the pitch.
3. If it's close to 1.27 mm (50 mil) you have a COASt-style module.
4. If it's close to 1.0 mm or 0.6 mm, you have something else and the
   `CARD_WIDTH` will be smaller — **also update `PITCH` constant in
   `kicad/scripts/build_slot_footprint.py`**.

## After measuring

1. Edit the constants at the top of
   `kicad/scripts/build_slot_footprint.py`.
2. Re-run:
   ```sh
   python3 kicad/scripts/build_slot_footprint.py
   ```
3. The `.kicad_mod` file is overwritten. KiCad will pick up the new
   geometry the next time the PCB is opened.

## Sanity check

The card width should equal:

```
CARD_WIDTH = 80 * PITCH + 2 * NOTCH_WIDTH + 2 * END_MARGIN
```

(80 contacts at PITCH spacing, plus the two notches between them, plus
end margins.) If your measured `CARD_WIDTH` doesn't match this for the
default `PITCH=1.27`, the pitch is probably wrong — try 1.0 mm or
0.6 mm and recompute.
