// ----------------------------------------------------------------------
// Testbench — exercises cache_controller against a bus model with a
// behavioural tag SRAM. Run with iverilog:
//
//   $ iverilog -g2012 -o /tmp/tb cache_controller.v tb_cache_controller.v
//   $ vvp /tmp/tb
//
// Cases:
//   1. Reset → invalidate sweep clears all tags
//   2. First read at a given address → miss, snarf, tag updated
//   3. Same read again → hit, /TA driven by us
//   4. Read at different index → miss
//   5. Original line still cached → hit
// ----------------------------------------------------------------------

`timescale 1ns/100ps

module tb_cache_controller;

    reg          sys_clk = 1'b0;
    reg          hreset_n, sreset_n, l2_dis_n;
    reg  [12:0]  cpu_a_tag;
    reg  [13:0]  cpu_a_index;
    reg  [1:0]   cpu_a_beat;
    reg          ts_n, tbst_n, aack_n, ttype0;
    reg          ta_chipset_n;
    wire         ta_drive_n, ta_oe_n;
    wire         ta_in_n = ta_drive_n & ta_chipset_n;
    wire         mem_inhibit_n, mem_inhibit_oe_n;

    wire [13:0]  tag_index;
    wire         data_oe_n, data_we_n, data_ce_n;
    wire [1:0]   burst_a;
    wire         tag_oe_n, tag_we_n, tag_ce_n;
    reg  [13:0]  tag_dq_in;
    wire [13:0]  tag_dq_out;
    wire         tag_dq_oe;

    cache_controller dut (
        .sys_clk(sys_clk),
        .hreset_n(hreset_n),
        .sreset_n(sreset_n),
        .l2_dis_n(l2_dis_n),
        .cpu_a_tag(cpu_a_tag),
        .cpu_a_index(cpu_a_index),
        .cpu_a_beat(cpu_a_beat),
        .tag_index(tag_index),
        .ts_n(ts_n),
        .tbst_n(tbst_n),
        .aack_n(aack_n),
        .ttype0(ttype0),
        .ta_in_n(ta_in_n),
        .ta_drive_n(ta_drive_n),
        .ta_oe_n(ta_oe_n),
        .mem_inhibit_n(mem_inhibit_n),
        .mem_inhibit_oe_n(mem_inhibit_oe_n),
        .data_oe_n(data_oe_n),
        .data_we_n(data_we_n),
        .data_ce_n(data_ce_n),
        .burst_a(burst_a),
        .tag_oe_n(tag_oe_n),
        .tag_we_n(tag_we_n),
        .tag_ce_n(tag_ce_n),
        .tag_dq_in(tag_dq_in),
        .tag_dq_out(tag_dq_out),
        .tag_dq_oe(tag_dq_oe)
    );

    // ---- Behavioural tag SRAM (16K × 14) ----
    reg [13:0] tag_mem [0:16383];
    integer    i;

    always @(*) begin
        tag_dq_in = (!tag_ce_n && !tag_oe_n) ? tag_mem[tag_index] : 14'bx;
    end
    always @(posedge sys_clk) begin
        if (!tag_ce_n && !tag_we_n && tag_dq_oe)
            tag_mem[tag_index] <= tag_dq_out;
    end

    // ---- 50 MHz clock ----
    always #10 sys_clk = ~sys_clk;

    // ---- Counters ----
    integer n_hits = 0, n_misses = 0;
    always @(posedge sys_clk) begin
        if (dut.state == 3'd3) n_hits   <= n_hits + 1;     // S_HIT_READ
        if (dut.state == 3'd4) n_misses <= n_misses + 1;   // S_MISS_SNARF
    end

    // ---- CPU read task ----
    task cpu_read;
        input [12:0] tag_;
        input [13:0] idx_;
        input        memory_supplies;
        integer beat;
        begin
            $display("[%0t] CPU read tag=%h idx=%h", $time, tag_, idx_);
            @(posedge sys_clk);
            cpu_a_tag   <= tag_;
            cpu_a_index <= idx_;
            cpu_a_beat  <= 2'b00;
            ttype0      <= 1'b0;          // read
            tbst_n      <= 1'b0;
            ts_n        <= 1'b0;
            @(posedge sys_clk);
            ts_n        <= 1'b1;
            @(posedge sys_clk);
            aack_n      <= 1'b0;
            @(posedge sys_clk);
            aack_n      <= 1'b1;
            for (beat = 0; beat < 4; beat = beat + 1) begin
                if (memory_supplies && mem_inhibit_n) begin
                    @(posedge sys_clk);
                    ta_chipset_n <= 1'b0;
                    @(posedge sys_clk);
                    ta_chipset_n <= 1'b1;
                end else begin
                    @(posedge sys_clk);
                end
            end
            @(posedge sys_clk);
        end
    endtask

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_cache_controller);

        hreset_n = 1'b0; sreset_n = 1'b1; l2_dis_n = 1'b1;
        cpu_a_tag = 0; cpu_a_index = 0; cpu_a_beat = 0;
        ts_n = 1; tbst_n = 1; aack_n = 1; ttype0 = 0;
        ta_chipset_n = 1;

        for (i = 0; i < 16384; i = i + 1) tag_mem[i] = 14'h3FFF;

        repeat (5) @(posedge sys_clk);
        hreset_n = 1'b1;

        // Wait for invalidate sweep
        wait (dut.state == 3'd1);   // S_IDLE
        $display("[%0t] reset complete", $time);

        // Verify all entries are 0
        for (i = 0; i < 16384; i = i + 1) begin
            if (tag_mem[i] !== 14'b0) begin
                $display("FAIL: tag_mem[%0d] = %h after invalidate", i, tag_mem[i]);
                $finish;
            end
        end
        $display("[%0t] tag invalidate verified", $time);

        cpu_read(13'h0A0, 14'h100, 1);   // miss
        cpu_read(13'h0A0, 14'h100, 0);   // hit
        cpu_read(13'h0A1, 14'h200, 1);   // miss
        cpu_read(13'h0A0, 14'h100, 0);   // hit (still cached)

        $display("[%0t] hits=%0d misses=%0d", $time, n_hits, n_misses);
        if (n_hits >= 8 && n_misses >= 8)
            $display("PASS");
        else
            $display("FAIL");
        $finish;
    end

    initial begin
        #5000000;
        $display("TIMEOUT");
        $finish;
    end

endmodule
