# Build the CPLD bitstream and run simulation.
#
# Targets:
#   make sim     — run testbench in iverilog
#   make synth   — synthesise + fit for ATF1508AS
#   make clean
#
# Toolchain:
#   sim:    iverilog + vvp           (apt install iverilog)
#   synth:  yosys + atf15xx_yosys    (https://github.com/whitequark/prjbureau)
#           or WinCUPL on Windows for the official Atmel flow.

VERILOG := cache_controller.v
TB      := tb_cache_controller.v

BUILD ?= build

.PHONY: sim synth clean

sim: $(BUILD)/tb
	cd $(BUILD) && vvp tb

$(BUILD)/tb: $(VERILOG) $(TB) | $(BUILD)
	iverilog -g2012 -o $@ $(VERILOG) $(TB)

$(BUILD):
	mkdir -p $(BUILD)

# atf15xx_yosys flow — produces a JEDEC file that Atmel's ATMISP
# programmer can write to a blank ATF1508AS.
synth: $(BUILD)/cache_controller.jed

$(BUILD)/cache_controller.jed: $(VERILOG) | $(BUILD)
	yosys -p "synth_coolrunner2 -top cache_controller; write_blif $(BUILD)/cache_controller.blif" $(VERILOG)
	@echo
	@echo "yosys synthesis done. Next steps for ATF1508AS:"
	@echo "  1. install prjbureau: pip install prjbureau"
	@echo "  2. fuse: python -m prjbureau.fuse $(BUILD)/cache_controller.blif --device ATF1508AS -o $(BUILD)/cache_controller.jed"
	@echo "  3. write to chip: ATMISP --device ATF1508AS --jed $(BUILD)/cache_controller.jed --program"

clean:
	rm -rf $(BUILD)
