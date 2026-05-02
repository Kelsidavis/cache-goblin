# Cache controller HDL

Verilog implementation of the cache controller targeting the
ATF1508AS-7AU100 CPLD.

## Files

- `cache_controller.v` — synthesisable RTL. ~250 lines, ~70 macrocells
  estimated (well under the 128-macrocell budget on the part).
- `tb_cache_controller.v` — Icarus Verilog testbench. Models a simple
  60x bus + chipset memory, exercises read miss / hit / write paths.
- `Makefile` — `make sim` runs the testbench; `make synth` runs yosys
  for the open-source ATF1508AS flow.

## Architecture summary

A 6-state FSM:

| State          | Purpose                                                  |
|----------------|----------------------------------------------------------|
| `S_INVALIDATE` | At reset: walk every tag entry clearing the valid bit.   |
| `S_IDLE`       | Wait for `/TS`. Pre-bias tag SRAM `/CE` and `/OE`.       |
| `S_LOOKUP`     | Tag SRAM data is valid this cycle. Compare and decide.   |
| `S_HIT_READ`   | Read hit — drive `/MEM_INHIBIT`, drive `/TA`, sequence the burst, drive data SRAM `/OE`. |
| `S_MISS_SNARF` | Read miss — observe `/TA` from chipset, write each beat into our data SRAM, update tag at the end. |
| `S_WRITE_HIT`  | Write hit — update the matching word in cache. (Memory also accepts the write — we don't assert `/MEM_INHIBIT`.) |

Write miss = no action (write-around). The data goes through to memory
because we don't assert `/MEM_INHIBIT`.

Critical-word-first burst: the SRAM burst counter starts at the CPU's
requested beat (`A27..A28`) and increments mod 4. Matches MPC603e §8.2.4.

## Open-collector outputs

`/TA`, `/MEM_INHIBIT`, and `/ARTRY` are all wired-AND on the bus —
multiple devices can drive them, so we use an open-collector output.
The CPLD outputs include both a `_drive_n` and `_oe_n` signal; on the
PCB these are external open-collector drivers (or use the ATF1508AS's
open-collector output mode if configured).

## Toolchain options

### Open source (recommended)

1. `apt install iverilog` for simulation
2. yosys + [prjbureau](https://github.com/whitequark/prjbureau) for
   ATF1508AS fitting. prjbureau is reverse-engineered from Atmel's
   programming format and produces JEDEC files compatible with the
   official ATMISP programmer.

### Vendor flow (Windows)

WinCUPL (free download from Microchip) — uses `.pld` source files in
ABEL-like syntax. We'd need to translate this Verilog to CUPL by hand,
so the open-source flow is simpler.

## Pin assignment

The ATF1508AS fitter assigns physical pins. The placeholder map in
`kicad/scripts/pin_maps.py` lists logical pins; once synthesis runs,
copy the assigned pin numbers into a `.pcf` (or equivalent) constraint
file and update the schematic/PCB.

For now, layout proceeds with the placeholder pin numbers — pin
assignment changes only require routing rework on the PCB, no
schematic changes.
