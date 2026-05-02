# Parts Selection — Modernized Cache Card

The original card had three problem parts:

1. **IDT 53-124-002 cache controller** — Apple-custom, never sold
   commercially, no datasheet, dead.
2. **IDT 71256 async SRAM** — long discontinued.
3. **IDT 71216 sync tag RAM** — discontinued.

Below: replacements that are in production today (as of 2026).

## Cache controller — Microchip ATF1508AS (recommended)

| Spec              | Value                                |
|-------------------|--------------------------------------|
| Family            | Atmel/Microchip ATF15xx CPLD         |
| Macrocells        | 128                                  |
| I/O voltage       | 5V native                            |
| Speed grade       | -7 (7.5 ns pin-to-pin) at minimum    |
| Package           | TQFP-100 (1508AS-7AU)                |
| Toolchain         | WinCUPL (free) or open `fizzim`/`a-z80` flow |
| Status            | In production at Microchip           |

Why it wins:

- **5V native** — no level shifters needed between the CPLD and either
  the slot or 5V SRAM. Massive simplification vs. picking a 3.3V CPLD.
- **128 macrocells** is comfortably above the ~80–100 needed for a
  write-through cache controller with snooping.
- **In production** with a free Microchip toolchain.

Alternative if 5V-native is not required (3.3V SRAM design):

- **Lattice MachXO2-1200HC** in TQFP-100. 1280 LUTs, 64 kbit block
  RAM (could absorb the tag store). Needs `74LVC8T245` level-shifters
  on the slot side. More parts but more headroom.

## Data SRAM — 8× ISSI IS61C1024AL-12K (512 KB build)

| Part            | Org       | Speed  | Volts | Package  | Status |
|-----------------|-----------|--------|-------|----------|--------|
| IS61C1024AL-12K | 128K × 8  | 12 ns  | 5V    | SOJ-32   | Active |

Eight chips × 128K × 8 = **1 MB** of physical SRAM, but the controller
only addresses the lower 64K entries of each (A16 tied low or driven
to 0 by the CPLD). Net cache: **64K × 64 bits = 512 KB.**

Why this part instead of 4× 64K×16:

- SOJ-32 is the same package family as the original card's SOJ-28. The
  PCB layout pattern (8 chips, 4 per side of the centre notch) carries
  over directly — only the pad pitch changes.
- 5V native, no level shifters.
- Currently in production at ISSI; second-source from Cypress
  (CY7C1009DV33) and Renesas (R1LV1008CSP).
- The "wasted" upper 64 K is effectively free; we can reserve a
  footprint option to populate as a 1 MB cache later if firmware
  ever supports it.

12 ns at 50 MHz bus = 60 ns of cycle time available. Plenty of margin.

## Tag SRAM — external

For a 512 KB cache with 32-byte lines, we have 16 K cache lines. With
256 MB of cacheable RAM, each tag is 9 bits + 1 valid bit = 10 bits.
**16 K × 10 ≈ 160 kbit** of tag store needed.

That's too big for any reasonable CPLD's internal RAM, so we use an
external async SRAM:

- **ISSI IS61C6416-12T** (64K × 16, 12 ns, 5V, TSOP-44) — single chip.
  We use 16K of the 64K depth (A14/A15 tied low) and 10 of the 16
  data bits. Lots of headroom; same family as the data SRAM.

Alternative if package availability gets tight:

- **IS61C1024AL-12K** in SOJ-32 used as 8K × 16, halving the line count
  with 64-byte lines. Saves a part type but slightly degrades hit
  rate. Stick with 6416 for the first build.

## Level shifters (only if mixing 3.3V and 5V)

If the chosen CPLD is 3.3V, every signal crossing into the 5V slot
needs translation:

- **TI SN74LVC8T245** — 8-bit bus transceiver, 3.3V↔5V, direction-
  controlled. Need ~14 of these for 64 data + 32 addr + control.
- Alternative: keep-it-simple bus switches like **Diodes PI3B16XXX**
  (zero-delay, voltage-translating), matching what the original "V"
  cards used.

For the ATF1508AS path: skip this entirely.

## Decoupling and passives

- 100 nF X7R per IC power pin (≥ one per chip, two for the CPLD).
- Bulk: 2× 10 µF ceramic at the slot power pins.
- Series-termination resistors (22 Ω 0603) on data + clock lines if
  signal integrity bites at 50 MHz.

## Summary BOM (512 KB, 5V build with ATF1508AS)

| Ref    | Qty | Part                  | Source       | Approx. price |
|--------|-----|-----------------------|--------------|---------------|
| U1     | 1   | ATF1508AS-7AU100      | Microchip    | $11           |
| U2-U9  | 8   | IS61C1024AL-12K       | ISSI         | $4 ea         |
| U10    | 1   | IS61C6416-12T         | ISSI         | $5            |
| C1-C20 | ~20 | 100 nF 0603 X7R       | Murata/etc.  | <$0.05 ea     |
| C_bulk | 2   | 10 µF 0805 X5R        | Murata       | $0.20 ea      |
| R*     | ~10 | 22 Ω 0603             | any          | <$0.05 ea     |
| J1     | 1   | (PCB edge fingers — no part) | -     | -             |
| J2     | 1   | 2×5 1.27 mm JTAG      | Samtec       | $1            |

**Total ICs: ~$50, total card ~$60–70 in qty 1.**

A 1 MB upgrade later would cost $0 in extra parts: the data SRAMs
already have the capacity; only a CPLD reflash and (if firmware
needs it) a tag-SRAM upgrade are required.
