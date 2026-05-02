# PCB Layout — current state

`kicad/cache6400.kicad_pcb` opens in pcbnew with all 18 components
placed on a 114 × 38 mm board outline matching the original module.

## What's done

- Board outline (Edge.Cuts): 114 × 38 mm rectangle with two 3 × 5 mm
  notches at the bottom edge for slot keying.
- All 18 components placed:
  - **FRONT (F.Cu):** J1 (slot fingers, embedded in board outline),
    U1 (CPLD), U10 (tag SRAM), J2 (JTAG), bulk caps, decoupling, pull
    resistors.
  - **BACK (B.Cu):** U2–U9, eight data SRAMs in a row across the back.
- Net assignments on every pad — pcbnew shows ratsnest immediately.
- Layer stack defined in the file:
  - **F.Cu** — top signal
  - **In1.Cu** — GND plane (reserved, not yet zoned)
  - **In2.Cu** — power plane (+5V/+3V3 split, not yet zoned)
  - **B.Cu** — bottom signal

## What's left (manual in pcbnew)

1. **Pour ground and power zones** on inner layers. In1.Cu becomes a
   solid GND fill. In2.Cu split between +5V (under the controller and
   tag SRAM) and +3.3V (under the data SRAMs if you go 3.3V; for the
   5V build, In2 is just +5V everywhere).

2. **Route data bus.** D0–D63 from slot fingers up to the SRAM bank on
   B.Cu. Each byte goes to one SRAM. Lengths should match within
   ~5 mm across the bus to avoid skew at 50 MHz — easy on a board this
   small.

3. **Route address bus.** A13–A26 (cache index) go to all 8 SRAMs in
   parallel — fan out as a bus on F.Cu/B.Cu.

4. **Route CPLD signals.** Slot signals to U1 on F.Cu. SRAM control
   (`/CE`, `/OE`, `/WE`) from U1 fans out to all SRAMs.

5. **Decoupling.** Add a 100 nF cap right next to each SRAM's VCC pin.
   The connectivity YAML only lists `C_DEC_U1a` and `C_DEC_U1b`;
   expand this to one per IC before sending to fab.

6. **Run DRC.** Tools → Design Rules Checker. Expect zero unrouted
   nets when done.

## Regenerating the placement

If you rearrange components in the connectivity YAML, regenerate:

```sh
python3 kicad/scripts/build_netlist.py     # → cache6400.net
python3 kicad/scripts/build_pcb.py         # → cache6400.kicad_pcb
```

**Warning:** regenerating overwrites manual routing. Do it before you
start routing, not after.

## Layer-stack rationale

Four layers is the minimum for clean routing with separate power and
ground. Because the slot has 32 address + 64 data + ~25 control = ~120
signals plus power/ground, two signal layers is necessary; one is too
crowded.

If JLCPCB's 2-layer pricing is enticing, the design *could* work on
2 layers by using one layer as a chunky ground fill with signal pours
in the gaps, but the data bus integrity at 50 MHz starts to suffer.
Stick with 4 layers for the first build.

## Open mechanical questions

The footprint generator's defaults match the measurements you took
(114 × 38, pitch 1.27, notch 3 × 5). If a sample card has extra
constraints we don't know about (e.g., a maximum-thickness component
zone near the slot, or a chamfer at the leading edge), they'll show
up only in physical fitting. Plan for one prototype-and-iterate cycle
before ordering quantity.
