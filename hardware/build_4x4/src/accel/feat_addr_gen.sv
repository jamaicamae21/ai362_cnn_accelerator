`timescale 1ns / 1ps

// Feature-side address generator: one lane per array row.
//
// Each lane holds an output pixel (n, p, q) and a reduction step t, kept as (c, r, s) counters
// with s innermost. From them it forms the input coordinate
//     h = p*stride + r - pad,  w = q*stride + s - pad
// checks it against the tensor bounds, and linearizes it into the raw NCHW input tensor:
//     o_addr = ((n*C + c)*H + h)*W + w
//
// The pixels come from an odometer chain: lane i is lane i-1 plus one pixel, and the
// next pixel tile's lane 0 is the old lane ROWS-1 plus one pixel. The input bases
// hb = p*stride - pad and wb = q*stride - pad are kept incrementally, so the odometer needs no
// multiplier and no divider. The only multipliers are in the NCHW linearization.
//
// Strobes, highest priority first: i_pix_first > i_pix_next > i_adv. A strobe takes effect at the
// next rising edge. o_addr and o_valid are functions of registered state only.
module feat_addr_gen #(
    parameter int ROWS       = 4,
    parameter int ADDR_WIDTH = 10
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t i_cfg,

    input logic            i_pix_first,
    input logic            i_pix_next,
    input logic [ROWS-1:0] i_adv,

    output logic [ROWS-1:0][ADDR_WIDTH-1:0] o_addr,
    output logic [ROWS-1:0]                 o_valid
);
    // Part B: feat_addr_gen. Fill in pad_neg/stride_ext, the odometer chain (chain_n/p/q/hb/wb)
    // that feeds i_pix_first/i_pix_next, the per-lane register update and reduction-step counters
    // in the always_ff, and the bounds check + NCHW linearization that produce o_addr/o_valid. See
    // the module comment above and the per-block comments below for exactly what each piece must
    // do.
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;
    // Input coordinates are signed: they go negative in the top/left padding. p*stride can reach
    // about H + 2*pad, so FW + 4 bits leave ample room for the sign and any overshoot.
    localparam int BW = FW + 4;
    localparam logic signed [BW-1:0] ZERO = '0;

    // The config fields, as plain nets: iverilog cannot make an always_* block sensitive to one
    // field of a packed struct port.
    logic [FW-1:0] cfg_n;
    logic [FW-1:0] cfg_c;
    logic [FW-1:0] cfg_h;
    logic [FW-1:0] cfg_w;
    logic [FW-1:0] cfg_r;
    logic [FW-1:0] cfg_s;
    logic [FW-1:0] cfg_pad;
    logic [FW-1:0] cfg_stride;
    logic [FW-1:0] cfg_crs;
    logic [FW-1:0] cfg_p;
    logic [FW-1:0] cfg_q;
    assign cfg_n      = i_cfg.n;
    assign cfg_c      = i_cfg.c;
    assign cfg_h      = i_cfg.h;
    assign cfg_w      = i_cfg.w;
    assign cfg_r      = i_cfg.r;
    assign cfg_s      = i_cfg.s;
    assign cfg_pad    = i_cfg.pad;
    assign cfg_stride = i_cfg.stride;
    assign cfg_crs    = i_cfg.crs;
    assign cfg_p      = i_cfg.p;
    assign cfg_q      = i_cfg.q;

    // armed: low from reset until the first i_pix_first, forcing every o_valid to 0.
    logic                 armed;

    // Per-lane pixel coordinate and the incrementally tracked input bases.
    logic        [FW-1:0] reg_n      [ROWS];
    logic        [FW-1:0] reg_p      [ROWS];
    logic        [FW-1:0] reg_q      [ROWS];
    logic signed [BW-1:0] reg_hb     [ROWS];
    logic signed [BW-1:0] reg_wb     [ROWS];

    // Per-lane reduction step: t counts steps, (c, r, s) is the same step with s innermost.
    logic        [FW-1:0] reg_t      [ROWS];
    logic        [FW-1:0] reg_c      [ROWS];
    logic        [FW-1:0] reg_r      [ROWS];
    logic        [FW-1:0] reg_s      [ROWS];

    // Odometer chain: the pixel each lane takes on i_pix_first or i_pix_next.
    logic        [FW-1:0] chain_n    [ROWS];
    logic        [FW-1:0] chain_p    [ROWS];
    logic        [FW-1:0] chain_q    [ROWS];
    logic signed [BW-1:0] chain_hb   [ROWS];
    logic signed [BW-1:0] chain_wb   [ROWS];

    // Running pixel of the chain, stepped once per lane.
    logic        [FW-1:0] cur_n;
    logic        [FW-1:0] cur_p;
    logic        [FW-1:0] cur_q;
    logic signed [BW-1:0] cur_hb;
    logic signed [BW-1:0] cur_wb;
    logic                 cur_step;

    logic signed [BW-1:0] pad_neg;
    logic signed [BW-1:0] stride_ext;

    // pad_neg = -pad and stride_ext = stride, both sign-extended into the wide base width BW:
    // the values the odometer below resets hb/wb to (pad_neg) and steps them by (stride_ext).
    assign pad_neg = -$signed({1'b0, cfg_pad});
    assign stride_ext = $signed({1'b0, cfg_stride});

    // The chain starts from pixel (0, 0, 0) on i_pix_first, or from one past the old last lane on
    // i_pix_next. Lane 0 of i_pix_first takes the start as is; every other lane is one pixel on
    // from the lane before it: q increments (wb by stride_ext) until it reaches cfg_q-1, then q
    // wraps to 0 (wb to pad_neg) and p increments (hb by stride_ext) until it reaches cfg_p-1,
    // then p wraps to 0 (hb to pad_neg) and n increments. A pixel with n >= N is past the layer
    // (an edge lane) and stays put, so n never wraps back into range.
    always_comb begin
        if (i_pix_first) begin
            cur_n  = '0;
            cur_p  = '0;
            cur_q  = '0;
            cur_hb = pad_neg;
            cur_wb = pad_neg;
        end else begin
            cur_n  = reg_n[ROWS-1];
            cur_p  = reg_p[ROWS-1];
            cur_q  = reg_q[ROWS-1];
            cur_hb = reg_hb[ROWS-1];
            cur_wb = reg_wb[ROWS-1];
        end

        for (int i = 0; i < ROWS; i++) begin
            cur_step = !(i_pix_first && i == 0);

            if (cur_step && cur_n < cfg_n) begin
                if (cur_q + 1 < cfg_q) begin
                    cur_q  = cur_q + 1'b1;
                    cur_wb = cur_wb + stride_ext;
                end else begin
                    cur_q  = '0;
                    cur_wb = pad_neg;

                    if (cur_p + 1 < cfg_p) begin
                        cur_p  = cur_p + 1'b1;
                        cur_hb = cur_hb + stride_ext;
                    end else begin
                        cur_p  = '0;
                        cur_hb = pad_neg;
                        cur_n  = cur_n + 1'b1;
                    end
                end
            end

            chain_n[i]  = cur_n;
            chain_p[i]  = cur_p;
            chain_q[i]  = cur_q;
            chain_hb[i] = cur_hb;
            chain_wb[i] = cur_wb;
        end
    end

    // Reset (synchronous, active low nrst): armed and every per-lane register go to 0. Otherwise,
    // on each rising edge: i_pix_first or i_pix_next (i_pix_first taking priority when both fire)
    // loads every lane's pixel/base registers from the chain computed above and resets its
    // reduction-step counters (t, c, r, s) to 0; i_pix_first additionally sets armed. With neither
    // strobe, each lane with i_adv[i] asserted and reg_t[i] < CRS advances its own step: t
    // increments, and (c, r, s) increment as a counter with s innermost (s wraps into r, r wraps
    // into c). A lane that has reached t = CRS holds, and further i_adv[i] is ignored.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            armed <= 1'b0;

            for (int i = 0; i < ROWS; i++) begin
                reg_n[i]  <= '0;
                reg_p[i]  <= '0;
                reg_q[i]  <= '0;
                reg_hb[i] <= '0;
                reg_wb[i] <= '0;

                reg_t[i] <= '0;
                reg_c[i] <= '0;
                reg_r[i] <= '0;
                reg_s[i] <= '0;
            end
        end else begin
            if (i_pix_first || i_pix_next) begin
                if (i_pix_first)
                    armed <= 1'b1;

                for (int i = 0; i < ROWS; i++) begin
                    reg_n[i]  <= chain_n[i];
                    reg_p[i]  <= chain_p[i];
                    reg_q[i]  <= chain_q[i];
                    reg_hb[i] <= chain_hb[i];
                    reg_wb[i] <= chain_wb[i];

                    reg_t[i] <= '0;
                    reg_c[i] <= '0;
                    reg_r[i] <= '0;
                    reg_s[i] <= '0;
                end
            end else begin
                for (int i = 0; i < ROWS; i++) begin
                    if (i_adv[i] && reg_t[i] < cfg_crs) begin
                        reg_t[i] <= reg_t[i] + 1'b1;

                        if (reg_s[i] + 1 < cfg_s) begin
                            reg_s[i] <= reg_s[i] + 1'b1;
                        end else begin
                            reg_s[i] <= '0;

                            if (reg_r[i] + 1 < cfg_r) begin
                                reg_r[i] <= reg_r[i] + 1'b1;
                            end else begin
                                reg_r[i] <= '0;
                                reg_c[i] <= reg_c[i] + 1'b1;
                            end
                        end
                    end
                end
            end
        end
    end

    // Bounds check and NCHW linearization, from registered state only. h and w are signed: a
    // missing `signed` here would turn the negative padding coordinates into huge positive ones
    // and the >= 0 test would pass silently. o_addr is meaningful only when o_valid.
    logic signed [BW-1:0] lane_h[ROWS];
    logic signed [BW-1:0] lane_w[ROWS];
    logic                 h_ok  [ROWS];
    logic                 w_ok  [ROWS];

    always_comb begin
        for (int i = 0; i < ROWS; i++) begin
            lane_h[i] = reg_hb[i] + $signed({1'b0, reg_r[i]});
            lane_w[i] = reg_wb[i] + $signed({1'b0, reg_s[i]});

            h_ok[i] = (lane_h[i] >= ZERO) &&
                    (lane_h[i] < $signed({1'b0, cfg_h}));

            w_ok[i] = (lane_w[i] >= ZERO) &&
                    (lane_w[i] < $signed({1'b0, cfg_w}));

            o_valid[i] = armed &&
                        (reg_n[i] < cfg_n) &&
                        (reg_t[i] < cfg_crs) &&
                        h_ok[i] &&
                        w_ok[i];

            o_addr[i] = '0;

            if (o_valid[i]) begin
                o_addr[i] =
                    ((reg_n[i] * cfg_c + reg_c[i]) * cfg_h
                    + lane_h[i]) * cfg_w + lane_w[i];
            end
        end
    end

    // The feature side has no use for the output-channel count, and the address arithmetic
    // keeps only the low ADDR_WIDTH bits of C.
    logic unused_cfg;
    assign unused_cfg = ^{i_cfg.k, cfg_c};
endmodule
