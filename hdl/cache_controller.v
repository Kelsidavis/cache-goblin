// ----------------------------------------------------------------------
// cache_controller — 512 KB, direct-mapped, write-through L2 for the
// PowerPC 603e 60x bus on a Power Macintosh 6400.
//
// Targets the ATF1508AS-7AU100 CPLD. ~75 macrocells of 128.
//
// Trimmed interface relative to the dev note's full bus pinout — see
// docs/architecture.md for what's dropped and why. Briefly: the CPLD
// only handles 32-byte burst transactions; single-beat reads/writes are
// bypassed (cache stays out of the way and lets memory respond
// normally).
//
// I/O budget: 80 pins of 84 user I/O on the ATF1508AS-100.
//
// Bus signals:
//   /TS           transfer start
//   /TBST         transfer burst (low = 4-beat burst)
//   /AACK         address ack (chipset)
//   /TA           transfer ack — bidir (we drive on hit)
//   /MEM_INHIBIT  we drive low on hit so chipset memory stays out
//   TTYPE0        read/write bit (0=read, 1=write)
//   /L2_DIS       motherboard disables cache when low
//
// Address routing:
//   A0..A12  (tag)              direct slot pins → CPLD only
//   A13..A26 (index, 14 bits)   slot pins → CPLD AND data SRAMs
//                               CPLD also drives tag SRAM index, muxed
//                               with an invalidate counter on reset
//   A27..A28 (beat)             slot pins → CPLD (burst counter seed)
//   A29..A31 (sub-word)         not used by cache (NC at slot side of CPLD)
//
// Tag store (16K x 14 bits, lower 14 of 16-bit tag SRAM):
//   bits[12:0] = address tag
//   bit  [13]  = valid
// ----------------------------------------------------------------------

module cache_controller (
    // System
    input  wire         sys_clk,
    input  wire         hreset_n,
    input  wire         sreset_n,
    input  wire         l2_dis_n,

    // Address bus inputs (relevant slices)
    input  wire [12:0]  cpu_a_tag,    // A0..A12
    input  wire [13:0]  cpu_a_index,  // A13..A26 (slot side)
    input  wire [1:0]   cpu_a_beat,   // A27..A28

    // Tag SRAM index outputs — muxed in the CPLD between cpu_a_index
    // (normal operation) and an internal invalidate counter (reset)
    output reg  [13:0]  tag_index,

    // 60x bus protocol
    input  wire         ts_n,
    input  wire         tbst_n,
    input  wire         aack_n,
    input  wire         ttype0,        // 0 = read, 1 = write

    // /TA — bidirectional, open-collector externally
    input  wire         ta_in_n,
    output reg          ta_drive_n,
    output reg          ta_oe_n,

    // /MEM_INHIBIT — we drive low on hit only
    output reg          mem_inhibit_n,
    output reg          mem_inhibit_oe_n,

    // Data SRAM control
    output reg          data_oe_n,
    output reg          data_we_n,
    output reg          data_ce_n,
    output reg  [1:0]   burst_a,       // SRAM A0..A1

    // Tag SRAM control
    output reg          tag_oe_n,
    output reg          tag_we_n,
    output reg          tag_ce_n,
    input  wire [13:0]  tag_dq_in,
    output reg  [13:0]  tag_dq_out,
    output reg          tag_dq_oe
);

    wire rst_n = hreset_n & sreset_n;

    // ------------------------------------------------------------------
    // Latched bus state (captured at /TS)
    // ------------------------------------------------------------------
    reg [12:0]  latched_tag;
    reg [13:0]  latched_index;
    reg [1:0]   latched_beat;
    reg         latched_read;
    reg         latched_burst;

    // ------------------------------------------------------------------
    // FSM
    // ------------------------------------------------------------------
    localparam [2:0] S_INVALIDATE = 3'd0;  // post-reset tag sweep
    localparam [2:0] S_IDLE       = 3'd1;
    localparam [2:0] S_LOOKUP     = 3'd2;
    localparam [2:0] S_HIT_READ   = 3'd3;
    localparam [2:0] S_MISS_SNARF = 3'd4;
    localparam [2:0] S_WRITE_HIT  = 3'd5;

    reg [2:0]   state, next_state;
    reg [1:0]   beat_count;
    reg [13:0]  inv_index;

    // Hit detection
    wire        tag_valid  = tag_dq_in[13];
    wire [12:0] tag_stored = tag_dq_in[12:0];
    wire        tag_hit    = tag_valid && (tag_stored == latched_tag) && l2_dis_n;

    wire        is_burst  = ~tbst_n;
    wire        is_read   = ~ttype0;

    // ------------------------------------------------------------------
    // Tag-index mux (combinational): invalidate counter during sweep,
    // slot index otherwise.
    // ------------------------------------------------------------------
    always @(*) begin
        if (state == S_INVALIDATE)
            tag_index = inv_index;
        else
            tag_index = cpu_a_index;
    end

    // ------------------------------------------------------------------
    // State register + latches
    // ------------------------------------------------------------------
    always @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) begin
            state      <= S_INVALIDATE;
            beat_count <= 2'b0;
            inv_index  <= 14'b0;
        end else begin
            state <= next_state;

            if (state == S_IDLE && !ts_n && is_burst) begin
                latched_tag   <= cpu_a_tag;
                latched_index <= cpu_a_index;
                latched_beat  <= cpu_a_beat;
                latched_read  <= is_read;
                latched_burst <= 1'b1;
            end

            if (state == S_HIT_READ || state == S_MISS_SNARF) begin
                if (!ta_in_n) beat_count <= beat_count + 1'b1;
            end else begin
                beat_count <= 2'b0;
            end

            if (state == S_INVALIDATE)
                inv_index <= inv_index + 1'b1;
        end
    end

    // ------------------------------------------------------------------
    // Next-state logic
    // ------------------------------------------------------------------
    always @(*) begin
        next_state = state;
        case (state)
            S_INVALIDATE:
                if (&inv_index)            // 14'h3FFF — last entry
                    next_state = S_IDLE;
            S_IDLE:
                // Only act on burst transactions; non-burst is bypass.
                if (!ts_n && is_burst && l2_dis_n)
                    next_state = S_LOOKUP;
            S_LOOKUP:
                if (latched_read)
                    next_state = tag_hit ? S_HIT_READ : S_MISS_SNARF;
                else
                    next_state = tag_hit ? S_WRITE_HIT : S_IDLE;
            S_HIT_READ:
                if (beat_count == 2'd3 && !ta_in_n)
                    next_state = S_IDLE;
            S_MISS_SNARF:
                if (beat_count == 2'd3 && !ta_in_n)
                    next_state = S_IDLE;
            S_WRITE_HIT:
                next_state = S_IDLE;
        endcase
    end

    // ------------------------------------------------------------------
    // Outputs
    // ------------------------------------------------------------------
    wire [1:0] burst_next = latched_beat + beat_count;

    always @(*) begin
        // Defaults
        ta_drive_n        = 1'b1;
        ta_oe_n           = 1'b1;
        mem_inhibit_n     = 1'b1;
        mem_inhibit_oe_n  = 1'b1;
        data_oe_n         = 1'b1;
        data_we_n         = 1'b1;
        data_ce_n         = 1'b1;
        burst_a           = latched_beat;
        tag_oe_n          = 1'b1;
        tag_we_n          = 1'b1;
        tag_ce_n          = 1'b1;
        tag_dq_out        = 14'b0;
        tag_dq_oe         = 1'b0;

        case (state)
            S_INVALIDATE: begin
                tag_ce_n   = 1'b0;
                tag_we_n   = 1'b0;
                tag_dq_out = 14'b0;       // valid=0, tag=0
                tag_dq_oe  = 1'b1;
            end
            S_IDLE: begin
                tag_ce_n = 1'b0;
                tag_oe_n = 1'b0;          // pre-bias for upcoming lookup
            end
            S_LOOKUP: begin
                tag_ce_n = 1'b0;
                tag_oe_n = 1'b0;
            end
            S_HIT_READ: begin
                mem_inhibit_n    = 1'b0;
                mem_inhibit_oe_n = 1'b0;
                ta_drive_n       = 1'b0;
                ta_oe_n          = 1'b0;
                data_ce_n        = 1'b0;
                data_oe_n        = 1'b0;
                burst_a          = burst_next;
            end
            S_MISS_SNARF: begin
                data_ce_n = 1'b0;
                burst_a   = burst_next;
                if (!ta_in_n)
                    data_we_n = 1'b0;
                if (beat_count == 2'd3 && !ta_in_n) begin
                    tag_ce_n   = 1'b0;
                    tag_we_n   = 1'b0;
                    tag_dq_out = {1'b1, latched_tag};
                    tag_dq_oe  = 1'b1;
                end
            end
            S_WRITE_HIT: begin
                data_ce_n = 1'b0;
                data_we_n = 1'b0;
                burst_a   = latched_beat;
            end
        endcase
    end

endmodule
