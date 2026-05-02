# Quilter input project

This directory is a Quilter-ready version of the cache card — same
schematic and netlist as `kicad/`, but the PCB is set up exactly the
way Quilter expects:

- **Single closed board outline** on `Edge.Cuts` (114 × 38 mm with
  35-25-20 keying notches).
- **All footprints loaded** (custom slot connector and SOJ-32, plus
  stock KiCad parts for everything else — the footprint library is
  symlinked from `../kicad/footprints/cache6400.pretty/`).
- **Netlist** matches the schematic (both generated from the same
  `docs/connectivity.yaml`).
- **J1 (slot connector) pre-placed and LOCKED** inside the outline
  at the bottom edge. Quilter won't move it. This is critical — the
  gold fingers must align with the card-edge slot in the host system.
- **All other components OUTSIDE the outline**, below the board, in
  two rows. Quilter will place them.
- **No traces.** Quilter will route from scratch.
- **Inner layer 1** user-named `gnd`, **inner layer 2** user-named
  `pwr`, so Quilter recognises them as ground and power planes.

## Files

- `cache6400.kicad_pro` — KiCad project
- `cache6400.kicad_sch` — schematic (verbatim copy from `kicad/`)
- `cache6400.kicad_pcb` — Quilter-ready board
- `footprints/cache6400.pretty/` → symlink to `../kicad/footprints/...`

## Submitting to Quilter

1. Zip the directory:
   ```sh
   cd /home/k/Desktop/cache\ card
   zip -r cache6400-quilter.zip kicad-quilter/
   ```
   (Resolve the symlink before zipping if Quilter needs flat files —
   `zip -ry` follows symlinks but verify the zip contains real files.)
2. Upload via Quilter's web UI.
3. After Quilter returns the routed board, drop it back into this
   directory under a different name (e.g. `cache6400.routed.kicad_pcb`)
   so the unrouted input stays available for re-runs.

## Regenerating

```sh
python3 ../kicad/scripts/build_quilter_project.py
```

This:
- Re-copies the schematic from `../kicad/`
- Regenerates the PCB with the locked-J1 + outside-others layout

If you want Quilter to also figure out the slot connector position,
remove the `locked=True` from `J1` in `build_quilter_project.py` —
but Quilter docs explicitly recommend pre-placing connectors, so we
leave it locked.

## What we tell Quilter to figure out

| Component | Pin count | Why it's a Quilter problem |
|-----------|-----------|----------------------------|
| U1 ATF1508AS CPLD     | 100 (~80 used) | Lots of fan-out |
| U10 IS61C6416 tag SRAM | 44             | Bidir bus to CPLD |
| U2..U9 IS61C1024AL × 8 | 32 ea          | 64-bit data bus, 14-bit index, control fan-out |
| J2 JTAG header        | 10             | 4 signal lines to CPLD |
| caps × 4, resistors × 2 | 2 ea          | Decoupling, pull strapping |

542 connections in 183 nets, with 80 of them being the bidir 64-bit
data bus from the slot through to the SRAMs.
