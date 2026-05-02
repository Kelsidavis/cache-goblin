# Photo Analysis — IDT7MP6071 rev04

What we can read from the high-resolution photos before any probing.

## Front side

Silkscreen:

- "Integrated Device Technology"
- "256KB CACHE"
- "G15 12 94VO" — UL file + week 12 of 1994
- "IDT7MP6071"
- "REV 04"

ICs:

- **U?** — IDT 53-124-002 (date F96360196). Large QFP, ~160 pins.
  Apple-custom cache controller manufactured by IDT. **Unobtainium.**
- **U?** — IDT 71216 S12PF (Y9640P). 16K×15 synchronous burst SRAM,
  66MHz. This is the **tag store**. 15-bit width = 14-bit tag +
  valid + dirty (or similar).

Passives on front: C1, C10–C15, R9–R12 (cluster near controller; likely
series-termination or pull-ups).

## Back side

Eight async SRAMs, 4 on each side of the centre notch:

- **U?** ×8 — IDT 71256 SA15Y (A9641P). 32K×8 async SRAM, 15ns.
  Total: 8 × 32K × 8 = 256 KB, organised as 32K × 64.

Passives: C2–C9 (one decap per SRAM), C16, C17, R1–R7, R13.

Sticker: "IDT7MP6071 S15M 9641AA".

## Edge connector

- 160-pin DIMM-style, two key notches, contact groups **35 / 25 / 20**
  (per Apple developer note and TinkerDifferent module catalogue).
- Contacts on both faces of the PCB.
- Same slot used on PowerMac 5400/5500/6360/6400/6500/TAM and
  Tanzania-based clones (4400 etc.).
- Full pinout is in `pinout.csv`, sourced from the *Macintosh
  Performa 6400 Developer Note*, Table 4-6.

## Inferences for the modern design

1. **64-bit data path** to the cache. The 603e L2 interface is 64-bit.
2. **15-bit tag** suggests address tag covers up to ~32 MB of cacheable
   memory at 32-byte cache-line granularity (typical 603e config).
3. The single QFP controller does: tag compare, hit/miss to CPU,
   SRAM address sequencing for 4-beat bursts, and write-back. All of
   this fits comfortably in a 1200-LUT CPLD.
4. The card uses both rails: tag SRAM and controller on +5V, and (per
   Apple's spec) data SRAM on +3.3V. The original IDT7MP6071 keeps
   its 5V-only IDT 71256 data SRAMs on the +5V rail and ignores +3.3V;
   later "V" cards moved data SRAM to 3.3V with FCT level-shifters.
   Our modern design must decide one rail strategy and stick with it
   — see `parts-selection.md`.
