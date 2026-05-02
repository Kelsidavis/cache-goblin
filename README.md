# Cache Goblin

A reverse-engineered, modernised drop-in L2 cache card for the Power
Macintosh 5400 / 6360 / 6400 / 6500 / 4400 / TAM and clones using the
Tanzania / Alchemy / Gazelle motherboards.

The original modules (IDT7MP6071, IDT7MPV6283, etc.) are out of
production and the IDT cache controllers (53-124-002, 53-496-000) are
unobtainium. **Cache Goblin** replaces the controller with a small CPLD
and uses currently-available SRAM, while keeping the same edge-connector
pinout and mechanical envelope so the card drops into the existing
socket.

![Cache Goblin front](docs/img/pcb_quilter_front.png)
![Cache Goblin back](docs/img/pcb_quilter_back.png)

## Specs

| | |
|---|---|
| **Cache size** | 512 KB direct-mapped write-through |
| **Tag store** | 16 K × 14 bits (IS61C6416) |
| **Data store** | 8× IS61C1024AL (32-bit-wide × 8 = 64-bit data bus) |
| **Controller** | Microchip ATF1508AS-7AU100 (CPLD, 100-pin TQFP) |
| **Bus speed** | 50 MHz (PowerPC 603e front-side) |
| **Card size** | 114 × 48 mm, 1.6 mm thick, 6 layers |
| **Stackup** | JLCPCB 6-layer 1.6 mm, ENIG, purple soldermask |
| **Connector** | 160-pin DIMM-style, 1.27 mm pitch, 35-25-20 keying |

## Layout

```
docs/                      Reverse-engineering notes & design docs
  pinout.csv               Slot pinout from Apple Performa 6400 Dev Note
  connectivity.yaml        Source of truth: components + nets
  architecture.md          Cache-controller architecture + memory map
  parts-selection.md       Modern parts catalogue + sourcing
  pcb-layout.md            Layout strategy
  603e-l2-interface.md     60x bus protocol details

hdl/                       Cache controller HDL
  cache_controller.v       Verilog for ATF1508AS
  tb_cache_controller.v    Icarus testbench
  Makefile                 make sim / make synth

kicad/                     Main KiCad 7 project
  cache6400.kicad_pcb      PCB with placement + routing
  cache6400.kicad_sch      Auto-generated schematic
  scripts/                 Generators (build_pcb.py, build_schematic.py, ...)
  footprints/cache6400.pretty/  Custom slot connector + SOJ-32 footprint

kicad-quilter/             Variant for upload to quilter.ai
  All components locked, no traces, ready for AI auto-routing

reference/                 Mac Performa 6400 Developer Note + scans
```

## Build pipeline

The whole project is regenerated from `docs/connectivity.yaml`:

```sh
# Sanity-check the netlist
python3 kicad/scripts/validate_connectivity.py

# Generate netlist + schematic + main PCB (with routing)
python3 kicad/scripts/build_netlist.py
python3 kicad/scripts/build_schematic.py
python3 kicad/scripts/build_pcb.py

# Generate Quilter-ready variant (locked placement, no traces)
python3 kicad/scripts/build_quilter_project.py
```

## Reference cards (originals)

| Module       | Size  | Year | Data SRAM       | Tag SRAM   | Controller  |
|--------------|-------|------|-----------------|------------|-------------|
| IDT7MP6071   | 256KB | 1994 | 8× IDT71256-15  | IDT71216   | IDT53-124   |
| IDT7MPV6283  | 256KB | 1997 | 1× IDT71V433    | IDT71V218  | IDT53-496   |
| IDT7MPV6076  | 512KB |      |                 |            | IDT53-124   |
| IDT7MPV6284  | 512KB |      | IDT71V433       | IDT71V218  | IDT53-496   |
| IDT7MPV6289  | 512KB |      |                 |            |             |

The "V" suffix marks 3.3 V cards, which add IDT 74FCT level-shifting
bus switches between the 5 V slot and 3.3 V SRAM.

## Status

Working draft. The schematic, PCB, and HDL are all generated.
Routing is in progress via [Quilter](https://quilter.ai/).
The Verilog cache controller still needs the `/HIT_LED` and `/ACT_LED`
diagnostic outputs wired up. Fab-ready gerbers and BOM are next.

## Credits

Designed by **Kelsi Davis**.

Slot pinout from the Apple *Macintosh Performa 6400 Developer Note*,
Apple Computer Inc. 1996, Tables 4-6 / 4-7. KiCad and the open-source
ecosystem (yosys, prjbureau, kiutils, potrace) made the modern half
possible. The original IDT engineers in Hillsboro made the historical
half possible.

> *MAY CONTAIN GOBLINS — IF SMOKE ESCAPES, CACHE IS EMPTY*
