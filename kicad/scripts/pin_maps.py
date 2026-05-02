"""
Pin maps for every component used in the cache card design.

Pin maps are dicts of `signal_name -> pin_number`. The signal names
match those used in `docs/connectivity.yaml`. Pin numbers are the
physical pins on the chosen package.
"""

# JEDEC SOJ-32 standard 128K x 8 SRAM (IS61C1024A).
SOJ32_128KX8 = {
    # pin 1 NC (A18 in 1Mx8)
    "A16":  2,
    "A14":  3,
    "A12":  4,
    "A7":   5,
    "A6":   6,
    "A5":   7,
    "A4":   8,
    "A3":   9,
    "A2":  10,
    "A1":  11,
    "A0":  12,
    "DQ0": 13,
    "DQ1": 14,
    "DQ2": 15,
    "GND": 16,
    "DQ3": 17,
    "DQ4": 18,
    "DQ5": 19,
    "DQ6": 20,
    "DQ7": 21,
    "/CE": 22,
    "A10": 23,
    "/OE": 24,
    "A11": 25,
    "A9":  26,
    "A8":  27,
    "A13": 28,
    "/WE": 29,
    # pin 30 NC (A17 in 1Mx8)
    "A15": 31,
    "VCC": 32,
    "VSS": 16,
}

# IS61C6416 — 64K x 16 SRAM, TSOP-II 44-pin.
TSOP44_64KX16 = {
    "A4":   1, "A3":   2, "A2":   3, "A1":   4, "A0":   5,
    "/CE":  6,
    "DQ0":  7, "DQ1":  8,
    "VCC":  9, "GND": 10,
    "DQ2": 11, "DQ3": 12, "DQ4": 13, "DQ5": 14,
    "/WE": 15,
    "/LB": 16, "/UB": 17,
    "DQ6": 18, "DQ7": 19,
    "VCC2":20, "GND2":21,
    "DQ8": 22, "DQ9": 23, "DQ10":24, "DQ11":25, "DQ12":26, "DQ13":27,
    "DQ14":28, "DQ15":29,
    "GND3":30, "VCC3":31,
    "/OE": 32,
    "A15": 33, "A14": 34, "A13": 35, "A12": 36, "A11": 37,
    "A10": 38, "A9":  39, "A8":  40, "A7":  41, "A6":  42, "A5":  43,
    "VSS": 10,
}

# Slot connector — pins 1..160 directly indexed.
SLOT_PINS = {str(i): i for i in range(1, 161)}

# ATF1508AS-100TQFP — pin numbers TBD until fitter runs.
#
# Trimmed from the verbose 60x bus signal list down to what a
# write-through cache controller actually needs. Dropped (relative to
# the dev note's full pinout):
#   TC0/1, TSIZ0..2 — cache only handles burst transactions
#   /CPU_BG, /CPU_BR — we're never bus master
#   /L2_BR, /L2_BG — copyback only
#   SHD, /ARTRY, /RSRV — no snooping
#   /GBL, /CI — handled via /L2_DIS
#   /WT — hardwired to GND (write-through is the only mode)
#   /ABB — redundant with /TS
#   /DBB — we use /TA edges
#   /TEA — observation only, can be tied off
#   CPU_A29..A31 — sub-word bits unused
#   TTYPE1..4 — only TTYPE0 (read/write) is needed
#
# Added:
#   TAG_INDEX_A0..A13 (14 OUTPUTS) — drives tag SRAM index directly so
#   the CPLD can sweep the tag store during reset to clear valid bits.
#   Slot's INDEX bits still come INTO the CPLD as inputs (for the
#   normal-operation pass-through).

def _build_cpld_map() -> dict[str, int]:
    signals = [
        # Tag bits from slot (A0..A12 of CPU bus)
        *[f"TAG_A{i}" for i in range(13)],
        # Index bits from slot (A13..A26 of CPU bus) — input to CPLD
        *[f"INDEX_A{i}" for i in range(14)],
        # Index bits TO tag SRAM — CPLD output (mux of slot index or invalidate counter)
        *[f"TAG_INDEX_A{i}" for i in range(14)],
        # Beat bits (A27..A28) — for burst counter
        "CPU_A27", "CPU_A28",
        # Read/write bit
        "TTYPE0",
        # Bus phase
        "SYS_CLK", "/HRESET", "/SRESET", "/TS", "/TBST", "/AACK",
        # /TA — bidirectional, open-drain
        "/TA",
        # Outputs to slot
        "/MEM_INHIBIT",
        "/L2_DIS",
        # Data SRAM control
        "BURST_A0", "BURST_A1",
        "/DATA_OE", "/DATA_WE", "/DATA_CE",
        # Tag SRAM control
        "/TAG_OE", "/TAG_WE", "/TAG_CE",
        # Diagnostic LEDs (active-low outputs)
        "/HIT_LED", "/ACT_LED",
        # Tag SRAM data — 10 bits used (9 tag + 1 valid; 13-bit tag would be too wide)
        # Actually we'll keep 13-bit tag but the Verilog packs into 14 bits;
        # tag SRAM is 16-bit wide, only lower 14 bits used.
        *[f"TAG_DQ{i}" for i in range(14)],
        # JTAG
        "TDI", "TDO", "TMS", "TCK",
    ]
    reserved = {12, 13, 37, 38, 62, 63, 87, 88}
    pmap: dict[str, int] = {}
    n = 1
    for sig in signals:
        while n in reserved:
            n += 1
        if n > 100:
            raise RuntimeError(
                f"CPLD pin overflow at signal {sig!r} (n={n}). "
                f"ATF1508AS-100 has 84 user I/O — current count is {len(pmap)+1}."
            )
        pmap[sig] = n
        n += 1
    pmap["VCC"] = 13
    pmap["GND"] = 12
    return pmap


CPLD_PINS = _build_cpld_map()

# Generic two-pin parts
TWO_PIN = {"1": 1, "2": 2}

# 2x05 JTAG header
JTAG_PINS = {str(i): i for i in range(1, 11)}


PIN_MAPS: dict[str, dict[str, int]] = {
    "CACHE_SLOT_PM6400":  SLOT_PINS,
    "ATF1508AS-7AU100":   CPLD_PINS,
    "IS61C1024AL-12K":    SOJ32_128KX8,
    "IS61C6416-12T":      TSOP44_64KX16,
    "Conn_2x05_Odd_Even": JTAG_PINS,
    "10uF":               TWO_PIN,
    "100nF":              TWO_PIN,
    "0R":                 TWO_PIN,
    "330R":               TWO_PIN,
    "LED_GREEN":          TWO_PIN,
    "LED_YELLOW":         TWO_PIN,
    "LED_RED":            TWO_PIN,
}


if __name__ == "__main__":
    print(f"CPLD pins assigned: {len(CPLD_PINS)} / 100 (84 user I/O max)")
    user_io = sum(1 for p in CPLD_PINS.values() if p not in {12, 13, 37, 38, 62, 63, 87, 88})
    print(f"  user I/O used: {user_io}")
