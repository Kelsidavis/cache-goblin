# Probe Protocol — superseded by developer note

**Status: not needed.** The full slot pinout is published in Apple's
*Macintosh Performa 6400 Developer Note*, Table 4-6 (1996), and is
captured verbatim in `pinout.csv`.

What you might still want to verify on hardware:

1. **L2_PRSNT (pin 135)** — confirm which rail the original IDT card
   ties this to (+5V or +3.3V). Both work electrically; need to
   match for the motherboard's presence detect.
2. **/WT (pin 51) state** — confirm whether the original card grounds
   this (write-through mode) or pulls it up (copyback). The IDT
   controllers' datasheets aren't public, so observe what the card
   actually drives or floats it.
3. **/L2_DIS (pin 100) routing** — verify motherboard side; the
   developer note says the chipset can disable the cache via this
   pin, useful for debugging.

These are minor verifications — not blockers for design. A 5-minute
multimeter session.
