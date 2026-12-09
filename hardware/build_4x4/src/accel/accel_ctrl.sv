`timescale 1ns / 1ps

// Array controller: runs one layer, tile by tile, on a single start pulse.
//
// Tile loop, pixel tiles inner: for each channel tile (COLS output channels), for each pixel
// tile (ROWS output pixels). One output tile is
//
//   STROBE    one cycle: the tile strobe that moves the address generators and the router onto
//             this tile, and no pop.
//   FEED      pipeline_en held; lane i of each edge pops on FEED cycles i .. i+CRS-1, which
//             builds the diagonal skew, and FEED runs on until the last product has reached the
//             far-corner PE's accumulator, through zero injection once the pops stop.
//   LOAD_CLR  one cycle: shift_load and accu_clr together; the shift register captures the
//             finished sums while the accumulators clear.
//   SHIFT     COLS columns of GROUPS cycles each: drain column d presents column COLS-1-d on every
//             row, which the router writes as output channel k0 + COLS-1-d, OUT_PORTS rows per
//             cycle (row group g = 0 .. GROUPS-1). shift_en moves the next column in on the last
//             group of every column but the last. shift_en is never high together with
//             shift_load.
//
// GROUPS = ceil(ROWS / OUT_PORTS). With OUT_PORTS = ROWS (the default) GROUPS is 1 and SHIFT is
// COLS cycles, one column per cycle; a smaller OUT_PORTS gives the output scratchpad fewer write
// ports at the cost of a longer drain.
//
// After the last tile, DONE pulses o_done for one cycle; every output write has committed by
// then. The loop ends need no tile counts: the channel loop ends when k0 + COLS >= K, and the
// pixel loop ends when the router reports the pixel after the current tile is past the layer.
module accel_ctrl #(
    parameter int ROWS      = 4,
    parameter int COLS      = 4,
    parameter int OUT_PORTS = ROWS,

    localparam int GROUPS = (ROWS + OUT_PORTS - 1) / OUT_PORTS,
    localparam int GW     = GROUPS > 1 ? $clog2(GROUPS) : 1
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t i_cfg,
    input logic                  i_start,
    input logic                  i_pix_last,

    output logic o_busy,
    output logic o_done,

    output logic o_pix_first,
    output logic o_pix_next,
    output logic o_ch_first,
    output logic o_ch_next,
    output logic o_rewind,

    output logic [ROWS-1:0] o_feat_pop,
    output logic [COLS-1:0] o_filt_pop,

    output logic pe_pipeline_en,
    output logic pe_pipeline_clr,
    output logic pe_accu_clr,
    output logic pe_shift_load,
    output logic pe_shift_en,

    output logic                                  o_drain,
    output logic [accel_pkg::CFG_FIELD_WIDTH-1:0] o_k,
    output logic [                        GW-1:0] o_row_grp
);
    // Part B: accel_ctrl. Fill in feed_last, grp_last and ch_last, the state register with its
    // counters in the always_ff, and every output in the always_comb. The module comment above
    // says what each state drives and for how many cycles; FEED's length is set by feed_last.
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;
    // Wide enough for CRS + ROWS + COLS with CRS at its largest.
    localparam int CW = FW + 2;

    // The config fields, as plain nets: iverilog cannot make an always_* block sensitive to one
    // field of a packed struct port.
    logic [FW-1:0] cfg_crs;
    logic [FW-1:0] cfg_k;
    assign cfg_crs = i_cfg.crs;
    assign cfg_k   = i_cfg.k;

    typedef enum logic [2:0] {
        S_IDLE,
        S_STROBE,
        S_FEED,
        S_LOAD_CLR,
        S_SHIFT,
        S_DONE
    } state_e;

    state_e          state;

    logic            reg_new_ch;  // the next STROBE starts a channel tile
    logic            reg_first;  // ... and it is the first channel tile of the layer
    logic   [FW-1:0] reg_k0;  // first output channel of the current channel tile
    logic   [CW-1:0] reg_cyc;  // FEED cycle
    logic   [FW-1:0] reg_d;  // drain column
    logic   [GW-1:0] reg_g;  // row group within the drain column

    logic            grp_last;
    assign grp_last = (reg_g == GROUPS - 1);

    // FEED's last cycle. The last operand pair is popped on cycle ROWS-1 + CRS-1 for the last
    // row (COLS-1 + CRS-1 for the last column), reaches the array edge one cycle later, crosses
    // to the far-corner PE, and lands in its accumulator two cycles after that.
    logic [CW-1:0] feed_last;
    assign feed_last = cfg_crs + ROWS + COLS;

    logic ch_last;
    assign ch_last = ({1'b0, reg_k0} + COLS >= {1'b0, cfg_k});

    always_ff @(posedge clk) begin
        if (!nrst) begin
            state      <= S_IDLE;
            reg_new_ch <= 1'b0;
            reg_first  <= 1'b0;
            reg_k0     <= '0;
            reg_cyc    <= '0;
            reg_d      <= '0;
            reg_g      <= '0;
        end else begin
            case (state)
                S_IDLE: begin
                    if (i_start) begin
                        state      <= S_STROBE;
                        reg_new_ch <= 1'b1;
                        reg_first  <= 1'b1;
                        reg_k0     <= '0;
                        reg_cyc    <= '0;
                        reg_d      <= '0;
                        reg_g      <= '0;
                    end
                end

                S_STROBE: begin
                    state      <= S_FEED;
                    reg_new_ch <= 1'b0;
                    reg_first  <= 1'b0;
                    reg_cyc    <= '0;
                end

                S_FEED: begin
                    if (reg_cyc == feed_last) begin
                        state   <= S_LOAD_CLR;
                        reg_cyc <= '0;
                    end else begin
                        reg_cyc <= reg_cyc + 1'b1;
                    end
                end

                S_LOAD_CLR: begin
                    state <= S_SHIFT;
                    reg_d <= '0;
                    reg_g <= '0;
                end

                S_SHIFT: begin
                    if (grp_last) begin
                        reg_g <= '0;

                        if (reg_d == COLS - 1) begin
                            reg_d <= '0;

                            if (!i_pix_last) begin
                                state      <= S_STROBE;
                                reg_new_ch <= 1'b0;
                            end else if (!ch_last) begin
                                state      <= S_STROBE;
                                reg_new_ch <= 1'b1;
                                reg_k0     <= reg_k0 + COLS;
                            end else begin
                                state <= S_DONE;
                            end
                        end else begin
                            reg_d <= reg_d + 1'b1;
                        end
                    end else begin
                        reg_g <= reg_g + 1'b1;
                    end
                end

                S_DONE: begin
                    state <= S_IDLE;
                end

                default: begin
                    state <= S_IDLE;
                end
            endcase
        end

    end

    always_comb begin
        o_busy          = (state != S_IDLE);
        o_done          = 1'b0;

        o_pix_first     = 1'b0;
        o_pix_next      = 1'b0;
        o_ch_first      = 1'b0;
        o_ch_next       = 1'b0;
        o_rewind        = 1'b0;

        o_feat_pop      = '0;
        o_filt_pop      = '0;

        pe_pipeline_en  = 1'b0;
        pe_pipeline_clr = 1'b0;
        pe_accu_clr     = 1'b0;
        pe_shift_load   = 1'b0;
        pe_shift_en     = 1'b0;

        o_drain         = 1'b0;
        o_k             = '0;
        o_row_grp       = '0;

        case (state)
            S_STROBE: begin
                if (reg_new_ch) begin
                    o_pix_first = 1'b1;

                    if (reg_first)
                        o_ch_first = 1'b1;
                    else
                        o_ch_next = 1'b1;
                end else begin
                    o_pix_next = 1'b1;
                    o_rewind   = 1'b1;
                end
            end

            S_FEED: begin
                pe_pipeline_en = 1'b1;

                for (int i = 0; i < ROWS; i++) begin
                    if ((reg_cyc >= i) &&
                        (reg_cyc < i + cfg_crs))
                        o_feat_pop[i] = 1'b1;
                end

                for (int j = 0; j < COLS; j++) begin
                    if ((reg_cyc >= j) &&
                        (reg_cyc < j + cfg_crs))
                        o_filt_pop[j] = 1'b1;
                end
            end

            S_LOAD_CLR: begin
                pe_shift_load = 1'b1;
                pe_accu_clr   = 1'b1;
            end

            S_SHIFT: begin
                o_drain   = 1'b1;
                o_k       = reg_k0 + COLS - 1 - reg_d;
                o_row_grp = reg_g;

                if (grp_last && (reg_d < COLS - 1))
                    pe_shift_en = 1'b1;
            end

            S_DONE: begin
                o_done = 1'b1;
            end

            default: begin
            end
        endcase

    end

    // The controller needs only CRS and K; the address generators and the router read the rest.
    logic unused_cfg;
    assign unused_cfg = ^{
        i_cfg.n, i_cfg.c, i_cfg.h, i_cfg.w, i_cfg.r, i_cfg.s, i_cfg.pad, i_cfg.stride, i_cfg.p,
        i_cfg.q, i_cfg.pq, i_cfg.kpq
    };
endmodule
