# Architecture — modern 512 KB write-through cache

## Block diagram

```
                  Cache slot edge (J1, 160 pins)
   ┌─────────────────────────────────────────────────────────┐
   │  +5V  +3.3V  GND  SYS_CLK  /TS …  A0–A31  D0–D63  /TA … │
   └──┬───────┬────┬───────┬──────────┬───────┬───────┬──────┘
      │       │    │       │          │       │       │
      │   ┌───┴────┴───────┴──────────┴───────┴───────┴───┐
      │   │              ATF1508AS CPLD (U1)              │
      │   │  Hit/miss FSM, burst sequencer, /TA driver,   │
      │   │  /MEM_INHIBIT driver, tag store control       │
      │   └─┬─────────────┬───────────────┬───────────────┘
      │     │             │               │
      │     │  ┌──────────┴──────────┐    │
      │     │  │  Tag SRAM  (U10)    │    │
      │     │  │  IS61C6416  64Kx16  │    │
      │     │  │  used as 16Kx10     │    │
      │     │  └─────────────────────┘    │
      │     │                             │
      │   ┌─┴─────────────────────────────┴────────────────┐
      │   │  SRAM bank: 8× IS61C1024AL  (U2–U9)            │
      │   │  Each 128Kx8, only lower 64Kx8 used → 64Kx64   │
      │   │  Drives D[0:63] direct on read hit             │
      │   └────────────────────────────────────────────────┘
      │
      └─── Power (+5V 5%, +3.3V 5%) — both rails come from slot.
           Tag-RAM and CPLD on +5V; Data-RAM bank on +5V too
           (5V design — see parts-selection.md).
```

## Memory map

- Cacheable region: lower 256 MB of physical address space (everything
  the chipset routes to DRAM).
- Cache size: 512 KB = 65536 × 64-bit words.
- Cache lines: 32 bytes (4 beats × 8 bytes), 16384 lines total.
- Organisation: **direct-mapped, write-through**.
- Tag width: 13 bits address tag + 1 valid = 14 bits per entry.

Address fields (PPC big-endian, A0=MSB, A31=LSB):

| Bit field | Purpose                       | Width |
|-----------|-------------------------------|-------|
| A0..A3    | Always 0 (256 MB cacheable)   | 4     |
| A4..A12   | **Tag** (compared in CPLD)    | 9     |
| A13..A26  | **Index** (cache-line select) | 14    |
| A27..A28  | **Beat** within 32-byte line  | 2     |
| A29..A31  | Byte within 8-byte word       | 3     |

In practice we tag A0..A12 (13 bits) so the cacheable range can grow
to 4 GB if the chipset ever supports it; the tag SRAM has the bits to
spare.

## Address routing

The CPLD does NOT pass address bits through itself for SRAM addressing.
Slot address pins go straight to the SRAM banks; the CPLD only
generates the burst-counter bits.

| SRAM bank      | Pin    | Source                        |
|----------------|--------|-------------------------------|
| Data SRAM A0   | A[0]   | CPLD burst counter bit 0      |
| Data SRAM A1   | A[1]   | CPLD burst counter bit 1      |
| Data SRAM A2   | A[2]   | Slot pin 115 (A26)            |
| Data SRAM A3   | A[3]   | Slot pin 117 (A22) — wait, see note |
| Data SRAM A4..A15 | …   | Slot index bits A13..A24      |
| Tag SRAM A0    | …      | Slot pin 33 (A29? — see note) |
| Tag SRAM A0..A13 | …    | Slot index bits A13..A26      |

> **Note:** the slot pinout interleaves address bits across the
> connector (A0/A2 odd-side, A1/A3 even-side, etc.). The exact slot
> pin → cache-index mapping is in `connectivity.yaml`; this table
> just shows the logical mapping.

The data SRAM gets a burst sequence (0,1,2,3 with critical-word-first
wrap) on its A0–A1 from the CPLD; the upper 14 bits stay constant
during the burst.

## CPLD responsibilities

The CPLD (U1, ATF1508AS-7AU100) implements:

1. **Tag lookup.** On `/TS` falling, latch A0–A12 and the index. Drive
   tag SRAM `/CE`, `/OE`. Compare returned tag against latched A0–A12
   plus valid bit.
2. **Hit response.** On hit + read transaction: assert `/MEM_INHIBIT`,
   drive `/OE` on data SRAM, sequence burst counter, assert `/TA` on
   each beat. Track `/AACK` for handoff to data phase.
3. **Miss handling (read).** Watch the chipset's data return: snarf
   data into the cache by driving SRAM `/WE` while the chipset drives
   `D[0:63]`. Update tag entry on completion.
4. **Write handling.** Write-through. On any cacheable write: update
   the cache (write-allocate or write-around — choose write-around
   for simplicity, only update if already cached). Always let the
   write reach main memory (don't assert `/MEM_INHIBIT`).
5. **Invalidate / disable.** Watch `/L2_DIS`. When low, mark all valid
   bits dirty (or just refuse to assert hit) until released.
6. **Reset.** On `/HRESET` or `/SRESET`, walk the tag SRAM clearing
   valid bits. ~16K cycles.

Estimated macrocell count for write-through controller:

| Block              | Macrocells |
|--------------------|------------|
| Tag latch (13-bit) | 13         |
| Tag comparator     | 14         |
| Burst counter      | 4          |
| Bus FSM (8 states) | 6          |
| /TA, /MEM_INHIBIT  | 4          |
| Tag invalidate FSM | 8          |
| Misc glue          | 20         |
| **Total**          | **~70**    |

ATF1508AS has 128 macrocells. Healthy margin.

## What's NOT implemented (deliberately)

- **Copyback mode.** Requires bus mastership (`/L2_BR`/`/L2_BG`
  protocol) and dirty bits. Substantial extra logic. Original IDT
  cards are write-through too — we match.
- **MESI snooping.** Single-CPU machine; nothing to snoop against.
  `SHD` and `/ARTRY` outputs are tied/floated appropriately.
- **Cache parity / ECC.** Original card had no parity. Skip.
- **Programmable cacheable region.** Hardwire the cacheable mask
  at synthesis time.
- **Single-beat (non-burst) caching.** The CPLD only handles 32-byte
  burst transactions. Non-burst reads/writes pass through to memory
  with no cache interaction. This drops a bunch of slot signals from
  the CPLD's I/O budget (`TC*`, `TSIZ*`, `A29..A31`) and keeps the
  ATF1508AS-100 well under its 84 user-I/O limit.

## CPLD I/O budget

Trimmed signal set, 80 of 84 user I/O on the ATF1508AS-100:

| Group           | Pins | Notes                                   |
|-----------------|------|-----------------------------------------|
| Tag bits in     | 13   | A0..A12 from slot                       |
| Index in        | 14   | A13..A26 from slot                      |
| Tag index out   | 14   | Drives tag SRAM A0..A13 (CPLD-mediated) |
| Beat bits       |  2   | A27, A28                                |
| Bus signals     |  6   | /TS, /TBST, /AACK, /L2_DIS, TTYPE0, /HRESET, /SRESET, SYS_CLK |
| /TA bidir       |  2   | drive + OE                              |
| /MEM_INHIBIT    |  2   | drive + OE                              |
| Data SRAM ctrl  |  5   | /CE, /OE, /WE, BURST_A0, BURST_A1       |
| Tag SRAM ctrl   |  3   | /CE, /OE, /WE                           |
| Tag SRAM data   | 14   | DQ0..DQ13 bidir                         |
| JTAG            |  4   | TDI, TDO, TMS, TCK                      |
| **Total**       | **80** |                                       |

Tag-index pass-through is the critical structural choice: without it,
we couldn't drive the tag SRAM index during reset, which means we
couldn't sweep the tag store to clear valid bits, which means cold
boot would have random valid bits → false hits → garbage data
returned to the CPU. Routing the index through the CPLD costs 14 pin
pairs but enables a clean reset.
