`timescale 1ns / 1ps

// Weight-side address generator: one lane per array column.
//
// Each lane walks one output channel's filter linearly over reduction step t: o_addr = base_j +
// t*step_stride, with base_j and the address both kept incrementally (no multiplier anywhere in
// this module). i_lane_stride and i_step_stride are runtime values set by the feeder top, so the
// same generator serves both memory layouts:
//     multiport KCRS:       (lane_stride, step_stride) = (crs, 1)
//     transposed [CRS][K]:  (lane_stride, step_stride) = (1, k)
//
// On i_ch_first, lane j takes channel j and base j*lane_stride, both by chained adds (lane j =
// lane j-1 + lane_stride for the base; the channel index needs no chain, since j is a compile-time
// constant). On i_ch_next, every lane's channel moves on by COLS and lane 0's base becomes the old
// last lane's base plus one more stride, chained to the rest -- so rolling the channel
// window on COLS channels costs COLS adds, not a multiply by COLS.
//
// Strobes, highest priority first: i_ch_first > i_ch_next > i_rewind > i_adv. A strobe takes
// effect at the next rising edge. o_addr and o_valid are functions of registered state only.
module filt_addr_gen #(
    parameter int COLS       = 4,
    parameter int ADDR_WIDTH = 10
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t                  i_cfg,
    input logic                  [ADDR_WIDTH-1:0] i_lane_stride,
    input logic                  [ADDR_WIDTH-1:0] i_step_stride,

    input logic            i_ch_first,
    input logic            i_ch_next,
    input logic            i_rewind,
    input logic [COLS-1:0] i_adv,

    output logic [COLS-1:0][ADDR_WIDTH-1:0] o_addr,
    output logic [COLS-1:0]                 o_valid
);
    // Part C: filt_addr_gen. Fill in the chained i_ch_first/i_ch_next candidates in the first
    // always_comb, the per-lane register update (armed, base/address/step, strobe priority
    // i_ch_first > i_ch_next > i_rewind > i_adv) in the always_ff, and the o_valid/o_addr outputs
    // in the final always_comb. See the module comment above for the address formula each variant
    // uses, and the per-block comments below for exactly what each piece must do.
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;

    // The config fields, as plain nets: iverilog cannot make an always_* block sensitive to one
    // field of a packed struct port (nor read one inside a process at all).
    logic [FW-1:0] cfg_k;
    logic [FW-1:0] cfg_crs;
    assign cfg_k   = i_cfg.k;
    assign cfg_crs = i_cfg.crs;

    // armed: low from reset until the first i_ch_first, forcing every o_valid to 0.
    logic                  armed;

    // Per-lane channel index, filter base, kept address and reduction step.
    logic [        FW-1:0] reg_kj    [COLS];
    logic [ADDR_WIDTH-1:0] reg_base  [COLS];
    logic [ADDR_WIDTH-1:0] reg_addr  [COLS];
    logic [        FW-1:0] reg_t     [COLS];

    // Chained candidates for i_ch_first / i_ch_next: the channel and base each lane takes if one
    // of those strobes fires this cycle.
    logic [        FW-1:0] chain_kj  [COLS];
    logic [ADDR_WIDTH-1:0] chain_base[COLS];

    // Running base of the chain, stepped by one lane_stride per lane.
    logic [ADDR_WIDTH-1:0] cur_base;

    // Compute chain_kj[j]/chain_base[j]: the channel and base lane j would take if i_ch_first or
    // i_ch_next fires this cycle. i_ch_first outranks i_ch_next (when both fire, start fresh from
    // channel/base 0). On i_ch_first, lane j gets channel j and base j*i_lane_stride, built by a
    // running base (cur_base) that adds one i_lane_stride per lane. On i_ch_next, lane 0's channel
    // and base come from the old last lane (reg_kj[COLS-1] + COLS, reg_base[COLS-1] +
    // i_lane_stride), chained onward the same way. If neither strobe fires this cycle the values
    // are unused.
    always_comb begin
        cur_base = '0;

        for (int j = 0; j < COLS; j++) begin
            if (i_ch_first) begin
                chain_kj[j] = j;
            end else begin
                chain_kj[j] = reg_kj[COLS-1] + 1'b1 + j;
            end

            if (j == 0) begin
                if (i_ch_first)
                    cur_base = '0;
                else
                    cur_base = reg_base[COLS-1] + i_lane_stride;
            end else begin
                cur_base = cur_base + i_lane_stride;
            end

            chain_base[j] = cur_base;
        end
    end

    // Reset (synchronous): armed and every per-lane register go to 0. Otherwise, on each rising
    // edge, in priority order: i_ch_first (sets armed too) or i_ch_next loads every lane's
    // reg_kj/reg_base from the chained candidates above, sets reg_addr to that same base, and
    // resets reg_t to 0. Else i_rewind resets reg_addr to reg_base and reg_t to 0, keeping the
    // bases. Else each lane with i_adv[j] asserted and reg_t[j] < CRS advances on its own:
    // reg_addr += i_step_stride and reg_t += 1. A lane that has reached t = CRS holds, and further
    // i_adv[j] is ignored.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            armed <= 1'b0;

            for (int j = 0; j < COLS; j++) begin
                reg_kj[j]   <= '0;
                reg_base[j] <= '0;
                reg_addr[j] <= '0;
                reg_t[j]    <= '0;
            end
        end else begin

            if (i_ch_first || i_ch_next) begin

                if (i_ch_first)
                    armed <= 1'b1;

                for (int j = 0; j < COLS; j++) begin
                    reg_kj[j]   <= chain_kj[j];
                    reg_base[j] <= chain_base[j];
                    reg_addr[j] <= chain_base[j];
                    reg_t[j]    <= '0;
                end

            end else if (i_rewind) begin

                for (int j = 0; j < COLS; j++) begin
                    reg_addr[j] <= reg_base[j];
                    reg_t[j]    <= '0;
                end

            end else begin

                for (int j = 0; j < COLS; j++) begin
                    if (i_adv[j] && reg_t[j] < cfg_crs) begin
                        reg_addr[j] <= reg_addr[j] + i_step_stride;
                        reg_t[j]    <= reg_t[j] + 1'b1;
                    end
                end

            end
        end
    end

    // o_valid[j] is high once armed, while lane j's channel (reg_kj[j]) is still < K and its
    // reduction step (reg_t[j]) is still < CRS; o_addr[j] is simply the lane's kept address
    // (reg_addr[j]). Both are functions of registered state only, never of i_adv, i_ch_first,
    // i_ch_next or i_rewind directly: the feeder reads o_addr in the cycle it pops the lane.
    always_comb begin
        for (int j = 0; j < COLS; j++) begin

            o_addr[j] = reg_addr[j];

            o_valid[j] = armed &&
                        (reg_kj[j] < cfg_k) &&
                        (reg_t[j] < cfg_crs);

        end
    end

    // The weight side has no use for the feature-tensor fields of the layer config.
    logic unused_cfg;
    assign unused_cfg = ^{
        i_cfg.n, i_cfg.c, i_cfg.h, i_cfg.w, i_cfg.r, i_cfg.s, i_cfg.pad, i_cfg.stride, i_cfg.p,
        i_cfg.q
    };
endmodule
