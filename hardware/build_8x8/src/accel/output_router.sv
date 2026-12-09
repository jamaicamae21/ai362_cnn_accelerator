`timescale 1ns / 1ps

// Output router: writes the array's drained partial sums into the output scratchpad.
//
// During each drain column every row r presents one result, i_psum[r], for output pixel r of the
// current pixel tile and output channel i_k. The router writes OUT_PORTS of those rows per cycle:
// on row group g, write port j carries row r = g*OUT_PORTS + j. It turns that identity into a
// write into the NCHW output tensor:
//     o_waddr[j] = ((n_r*K + k)*P + p_r)*Q + q_r = base_r + k*PQ
//     base_r     = n_r*KPQ + p_r*Q + q_r
// and suppresses the write (o_wen[j] = 0) when the row has no pixel (n_r >= N, an edge pixel
// tile), the column has no filter (k >= K, an edge channel tile), or r >= ROWS (the last row
// group of a ROWS that OUT_PORTS does not divide). With OUT_PORTS = ROWS (the default) there is
// one row group and port j is row j.
//
// Both terms are kept incrementally from the software-precomputed PQ and KPQ, so the module has
// no multiplier. Each row's pixel (n, p, q) and its base come from an odometer chain, the same one
// the feature address generator keeps: row i is row i-1 plus one pixel, and the next pixel tile's
// row 0 is the old row ROWS-1 plus one pixel. One pixel on adds 1 to the base, or KPQ - PQ + 1
// when it wraps into the next image. The chain moves on the controller's i_pix_first / i_pix_next
// strobes only. The channel term follows the filter address generator's pattern: reg_ktop holds
// (k0 + COLS-1)*PQ for the current channel tile, set on i_ch_first and rolled on by COLS*PQ on
// i_ch_next. Each pixel tile reloads reg_koff from it, and the last row group of every drain
// column steps reg_koff down by PQ, in step with the controller's i_k = k0 + COLS-1 - d.
// o_pix_last is high when the pixel after the last row is past the layer, so the current pixel
// tile is the last one of its channel tile.
module output_router #(
    parameter int ROWS       = 4,
    parameter int COLS       = 4,
    parameter int ACCU_WIDTH = 32,
    parameter int ADDR_WIDTH = 10,
    parameter int OUT_PORTS  = ROWS,

    localparam int GROUPS = (ROWS + OUT_PORTS - 1) / OUT_PORTS,
    localparam int GW     = GROUPS > 1 ? $clog2(GROUPS) : 1
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t i_cfg,

    input logic i_pix_first,
    input logic i_pix_next,
    input logic i_ch_first,
    input logic i_ch_next,

    input logic                                                         i_drain,
    input logic        [accel_pkg::CFG_FIELD_WIDTH-1:0]                 i_k,
    input logic        [                        GW-1:0]                 i_row_grp,
    input logic signed [                      ROWS-1:0][ACCU_WIDTH-1:0] i_psum,

    output logic [OUT_PORTS-1:0]                 o_wen,
    output logic [OUT_PORTS-1:0][ADDR_WIDTH-1:0] o_waddr,
    output logic [OUT_PORTS-1:0][ACCU_WIDTH-1:0] o_wdata,
    output logic                                 o_pix_last
);
    // Part C: output_router. Fill in img_step; the odometer chain (chain_n/p/q/base) and the
    // per-row pixel and base registers; o_pix_last; the channel term (last_col_pq, tile_pq,
    // ktop_next, reg_ktop, reg_koff); the per-port row select (sel_*); and the write ports
    // (o_wen/o_waddr/o_wdata). No multiplier: every product is built by additions.
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;

    // The config fields, as plain nets: iverilog cannot make an always_* block sensitive to one
    // field of a packed struct port.
    logic [        FW-1:0] cfg_n;
    logic [        FW-1:0] cfg_k;
    logic [        FW-1:0] cfg_p;
    logic [        FW-1:0] cfg_q;
    logic [ADDR_WIDTH-1:0] cfg_pq;
    logic [ADDR_WIDTH-1:0] cfg_kpq;
    assign cfg_n   = i_cfg.n;
    assign cfg_k   = i_cfg.k;
    assign cfg_p   = i_cfg.p;
    assign cfg_q   = i_cfg.q;
    assign cfg_pq  = ADDR_WIDTH'(i_cfg.pq);
    assign cfg_kpq = ADDR_WIDTH'(i_cfg.kpq);

    // Base step from the last pixel of image n to the first pixel of image n+1.
    logic [ADDR_WIDTH-1:0] img_step;
    assign img_step = cfg_kpq - cfg_pq + 1'b1;

    // Per-row output pixel, and its address at k = 0.
    logic [        FW-1:0] reg_n     [ROWS];
    logic [        FW-1:0] reg_p     [ROWS];
    logic [        FW-1:0] reg_q     [ROWS];
    logic [ADDR_WIDTH-1:0] reg_base  [ROWS];

    // Odometer chain: stage i is the pixel row i takes on a strobe.
    logic [        FW-1:0] chain_n   [ROWS];
    logic [        FW-1:0] chain_p   [ROWS];
    logic [        FW-1:0] chain_q   [ROWS];
    logic [ADDR_WIDTH-1:0] chain_base[ROWS];

    logic [        FW-1:0] cur_n;
    logic [        FW-1:0] cur_p;
    logic [        FW-1:0] cur_q;
    logic [ADDR_WIDTH-1:0] cur_base;
    logic                  cur_step;

    // The chain starts from pixel (0, 0, 0) on i_pix_first, or from one past the old last row
    // otherwise. Each further stage is one pixel on: q increments until Q-1, then wraps into p,
    // which wraps into n. A pixel with n >= N is past the layer and stays put. The base moves
    // with the pixel: one word on, or one image on when p wraps into n.
    always_comb begin     
        cur_n    = '0;
        cur_p    = '0;
        cur_q    = '0;
        cur_base = '0;
        cur_step = 1'b0;

        if (!i_pix_first) begin
            cur_n    = reg_n[ROWS-1];
            cur_p    = reg_p[ROWS-1];
            cur_q    = reg_q[ROWS-1];
            cur_base = reg_base[ROWS-1];
            cur_step = 1'b1;
        end

        for (int i = 0; i < ROWS; i++) begin
            if (i == 0) begin
                chain_n[i]    = cur_n;
                chain_p[i]    = cur_p;
                chain_q[i]    = cur_q;
                chain_base[i] = cur_base;
            end else begin
                chain_n[i]    = chain_n[i-1];
                chain_p[i]    = chain_p[i-1];
                chain_q[i]    = chain_q[i-1];
                chain_base[i] = chain_base[i-1];
            end

            if ((i > 0 || cur_step) && (chain_n[i] < cfg_n)) begin
                if (chain_q[i] == cfg_q - 1'b1) begin
                    chain_q[i] = '0;

                    if (chain_p[i] == cfg_p - 1'b1) begin
                        chain_p[i] = '0;
                        chain_n[i] = chain_n[i] + 1'b1;
                        chain_base[i] = chain_base[i] + img_step;
                    end else begin
                        chain_p[i] = chain_p[i] + 1'b1;
                        chain_base[i] = chain_base[i] + 1'b1;
                    end
                end else begin
                    chain_q[i] = chain_q[i] + 1'b1;
                    chain_base[i] = chain_base[i] + 1'b1;
                end
            end
        end

    end

    always_ff @(posedge clk) begin        
        if (!nrst) begin
            for (int i = 0; i < ROWS; i++) begin
                reg_n[i]    <= '0;
                reg_p[i]    <= '0;
                reg_q[i]    <= '0;
                reg_base[i] <= '0;
            end
        end else if (i_pix_first || i_pix_next) begin
            for (int i = 0; i < ROWS; i++) begin
                reg_n[i]    <= chain_n[i];
                reg_p[i]    <= chain_p[i];
                reg_q[i]    <= chain_q[i];
                reg_base[i] <= chain_base[i];
            end
        end

    end

    // With no strobe the chain starts from the last row, so stage 0 is the pixel after it.
    assign o_pix_last = (chain_n[0] >= cfg_n);

    // (COLS-1)*PQ and COLS*PQ, by an unrolled chain of adds rather than a multiply.
    logic [ADDR_WIDTH-1:0] last_col_pq;
    logic [ADDR_WIDTH-1:0] tile_pq;
    always_comb begin
        last_col_pq = '0;
        tile_pq     = '0;

        for (int i = 0; i < COLS; i++) begin
            tile_pq = tile_pq + cfg_pq;

            if (i < COLS - 1)
                last_col_pq = last_col_pq + cfg_pq;
        end
    end

    // reg_ktop = (k0 + COLS-1)*PQ, the channel term of a tile's first drain column; reg_koff is
    // i_k*PQ on every drain cycle. ktop_next is the value reg_ktop takes at this edge.
    logic [ADDR_WIDTH-1:0] reg_ktop;
    logic [ADDR_WIDTH-1:0] reg_koff;
    logic [ADDR_WIDTH-1:0] ktop_next;

    always_comb begin
        
ktop_next = reg_ktop;
        if (i_ch_first)
            ktop_next = last_col_pq;
        else if (i_ch_next)
            ktop_next = reg_ktop + tile_pq;

    end

    // A pixel strobe reloads the offset from ktop_next, so a channel strobe in the same cycle
    // counts. The last row group of a drain column steps it down to the next column's channel.
    always_ff @(posedge clk) begin         
        if (!nrst) begin
            reg_ktop <= '0;
            reg_koff <= '0;
        end else begin
            if (i_ch_first || i_ch_next)
                reg_ktop <= ktop_next;

            if (i_pix_first || i_pix_next)
                reg_koff <= ktop_next;
            else if (i_drain && (i_row_grp == GROUPS - 1))
                reg_koff <= reg_koff - cfg_pq;
        end

    end

    // Write port j carries row g*OUT_PORTS + j: a row-select mux per port, ahead of one adder per
    // port. A row past ROWS selects nothing.
    logic [        FW-1:0] sel_n   [OUT_PORTS];
    logic [ADDR_WIDTH-1:0] sel_base[OUT_PORTS];
    logic [ACCU_WIDTH-1:0] sel_psum[OUT_PORTS];
    logic                  sel_row [OUT_PORTS];

    always_comb begin
        for (int j = 0; j < OUT_PORTS; j++) begin
            int selected_row;

            selected_row = j;

            for (int g = 0; g < GROUPS; g++) begin
                if (g < int'(i_row_grp))
                    selected_row = selected_row + OUT_PORTS;
            end

            sel_n[j]    = '0;
            sel_base[j] = '0;
            sel_psum[j] = '0;
            sel_row[j]  = 1'b0;

            for (int r = 0; r < ROWS; r++) begin
                if (r == selected_row) begin
                    sel_n[j]    = reg_n[r];
                    sel_base[j] = reg_base[r];
                    sel_psum[j] = i_psum[r];
                    sel_row[j]  = 1'b1;
                end
            end
        end
    end

    always_comb begin
        o_wen   = '0;
        o_waddr = '0;
        o_wdata = '0;

        for (int j = 0; j < OUT_PORTS; j++) begin
            o_wen[j] = i_drain &&
                    sel_row[j] &&
                    (sel_n[j] < cfg_n) &&
                    (i_k < cfg_k);

            o_waddr[j] = sel_base[j] + reg_koff;
            o_wdata[j] = sel_psum[j];
        end

    end

    // The router needs only the output dimensions; the rest of the config feeds the operand side.
    logic unused_cfg;
    assign unused_cfg = ^{
        i_cfg.c, i_cfg.h, i_cfg.w, i_cfg.r, i_cfg.s, i_cfg.pad, i_cfg.stride, i_cfg.crs
    };
endmodule
