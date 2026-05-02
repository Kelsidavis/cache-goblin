# MPC603e L2 Cache Interface — Performa 6400 Implementation

**Source of truth:** *Macintosh Performa 6400 Developer Note*, Apple
Computer Inc., 1996. Tables 4-6 (pinout) and 4-7 (signal descriptions),
pages 49–51. PDF: `Mac_Performa_6400.pdf` (in repo root).

The 160-pin cache slot is the same as on the Power Macintosh 5400 and
is shared (electrically) with 5500/6500/TAM/4400 boards.

## Architecture

The L2 cache is a **lookaside cache** on the PowerPC 603e processor
bus. It snoops every transaction; on hit it sources/sinks data and
asserts `/MEM_INHIBIT` to lock the chipset memory controller out of
the same cycle.

The card carries the **cache controller, tag store, and data store** —
a complete cache subsystem on a DIMM, not a passive memory.

## Power rails on the slot

Both rails are present and the original IDT cards used both:

- **+5 V** — for the tag SRAM (5% tolerance per Apple's spec).
- **+3.3 V** — for the data SRAM (5% tolerance).

This contradicts the assumption in earlier notes that the 6400 was
5V-only. The "V" suffix on later modules (IDT7MPV6283 etc.) just
means they used 3.3V data SRAM and the FCT level-shifters needed to
talk to the rest of the 5V bus.

## Signal list (verified, Table 4-7)

### Bus-mastered by the CPU / chipset (cache observes)

| Signal      | Pins  | Notes                                                |
|-------------|-------|------------------------------------------------------|
| `SYS_CLK`   | 30    | 50 MHz system clock = `SYSCLOCK` on 603e             |
| `/HRESET`   | 26    | Hardware reset                                       |
| `/SRESET`   | 54    | Soft reset                                           |
| `A[0:31]`   | 32-130 (split) | Address bus. **A0 = MSB, A31 = LSB** (PPC big-endian) |
| `/TS`       | 28    | Transfer start (address-phase begin)                 |
| `/ABB`      | 111   | Address bus busy                                     |
| `/AACK`     | 107   | Address acknowledge                                  |
| `/DBB`      | 131   | Data bus busy                                        |
| `TTYPE[0:4]`| 56–60 | Transfer type                                        |
| `TC[0:1]`   | 23,24 | Transfer code                                        |
| `TSIZ[0:2]` | 137,139,140 | Transfer size                                  |
| `/TBST`     | 101   | Transfer burst in progress                           |
| `/GBL`      | 52    | Global (snoopable)                                   |
| `/CI`       | 103   | Cache-inhibit (don't cache this transaction)         |
| `/RSRV`     | 104   | Reservation (lwarx/stwcx)                            |
| `/TEA`      | 27    | Transfer error acknowledge                           |
| `/CPU_BG`   | 133   | CPU bus grant                                        |
| `/CPU_BR`   | 134   | CPU bus request                                      |

### Bidirectional / cache may drive

| Signal      | Pin   | Notes                                                |
|-------------|-------|------------------------------------------------------|
| `D[0:63]`   | many  | 64-bit data bus, **D0 = MSB, D63 = LSB**             |
| `/TA`       | 109   | Transfer ack — cache asserts on hit to terminate     |
| `/ARTRY`    | 110   | Address retry — cache asserts on snoop conflict      |
| `SHD`       | 141   | Share line — cache participates in MESI              |

### Cache-driven outputs

| Signal         | Pin   | Notes                                                |
|----------------|-------|------------------------------------------------------|
| `/MEM_INHIBIT` | 106   | Asserted on hit → blocks chipset memory controller   |
| `L2_PRSNT`     | 135   | Tied to a power rail on the card; motherboard senses |
| `/L2_BR`       | 21    | Cache requests bus (copyback mode only)              |

### Cache-driven inputs

| Signal      | Pin   | Notes                                                |
|-------------|-------|------------------------------------------------------|
| `/L2_DIS`   | 100   | Disable cache; contents invalidated when low         |
| `/L2_BG`    | 22    | Bus grant to cache (copyback mode only)              |
| `/WT`       | 51    | Mode select: write-through when asserted             |

### Reserved (do not connect on card)

Pins 53, 105, 136.

## Mode: write-through vs copyback

The `/WT` pin selects:

- **Write-through (`/WT` = 0):** every CPU write goes to both cache
  and main memory. Cache never owns dirty data, so it never needs
  bus mastership. `/L2_BR`/`/L2_BG` go unused.
- **Copyback (`/WT` = 1):** writes update only the cache, marked
  dirty. On replacement or snoop, cache must request the bus
  (`/L2_BR`), wait for grant (`/L2_BG`), and write back.

The original IDT controllers operate **write-through** (simpler,
slightly lower performance). We should match this for the first
build — avoids implementing 60x bus master logic in the CPLD.

## Big-endian numbering — implementation note

PowerPC numbers bits MSB-to-LSB. So `A0` is the most-significant
address bit and `D0` is the most-significant data bit. When we wire
this to commodity SRAM (which numbers little-endian), we need to
either:

1. Map `A[0]` (MSB) to SRAM `A[high]` and `A[31]` (LSB) to SRAM
   `A[low]`, or
2. Swap in the CPLD to keep the schematic readable.

Option 1 is fine since the cache doesn't care about bit order — it's
just a content-addressable store. We only need to be consistent.
