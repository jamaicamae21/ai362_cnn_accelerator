`timescale 1ns / 1ps

module systolic_array_core #(
    parameter int ROWS       = 4,
    parameter int COLS       = 4,
    parameter int DATA_WIDTH = 8,
    parameter int ACCU_WIDTH = 32
) (
    input logic clk,
    input logic nrst,

    input logic pe_pipeline_en,
    input logic pe_pipeline_clr,
    input logic pe_accu_clr,
    input logic pe_shift_load,
    input logic pe_shift_en,

    input  logic        [ROWS-1:0]                 i_feat_valid,
    input  logic        [COLS-1:0]                 i_filt_valid,
    input  logic signed [ROWS-1:0][DATA_WIDTH-1:0] i_feat,
    input  logic signed [COLS-1:0][DATA_WIDTH-1:0] i_filt,
    output logic signed [ROWS-1:0][ACCU_WIDTH-1:0] o_psum
);
    logic signed [DATA_WIDTH-1:0] feat[  ROWS][COLS+1];
    logic signed [DATA_WIDTH-1:0] filt[ROWS+1][  COLS];
    logic signed [ACCU_WIDTH-1:0] psum[  ROWS][COLS+1];

    // Part C: the array. The three arrays above are the wires between PEs: feat[r][c] enters
    // PE(r, c) from the left, filt[r][c] enters it from the top, psum[r][c] enters it from the
    // left. Fill in the four labelled blocks:
    //   g_feat     feat[r][0] is i_feat[r] when i_feat_valid[r] is 1, else 0.
    //   g_filt     filt[0][c] is i_filt[c] when i_filt_valid[c] is 1, else 0.
    //   g_psum     psum[r][0] is 0; o_psum[r] is psum[r][COLS], the output of the last PE.
    //   g_pe_cols  one PE named u_pe at every (r, c). Its o_feat goes to feat[r][c+1], its
    //              o_filt to filt[r+1][c], its o_psum to psum[r][c+1].

    for (genvar r = 0; r < ROWS; r++) begin : g_feat
        assign feat[r][0] = i_feat_valid[r] ? i_feat[r] : '0;
    end

    for (genvar c = 0; c < COLS; c++) begin : g_filt
        assign filt[0][c] = i_filt_valid[c] ? i_filt[c] : '0;
    end

    for (genvar r = 0; r < ROWS; r++) begin : g_psum
        assign psum[r][0] = '0;
        assign o_psum[r] = psum[r][COLS];
    end

    for (genvar r = 0; r < ROWS; r++) begin : g_pe_rows
        for (genvar c = 0; c < COLS; c++) begin : g_pe_cols
        PE #(
            .DATA_WIDTH(DATA_WIDTH),
            .ACCU_WIDTH(ACCU_WIDTH)
        ) u_pe (
            .clk         (clk),
            .nrst        (nrst),
            .pipeline_en (pe_pipeline_en),
            .pipeline_clr(pe_pipeline_clr),
            .accu_clr    (pe_accu_clr),
            .shift_load  (pe_shift_load),
            .shift_en    (pe_shift_en),
            .i_feat      (feat[r][c]),
            .i_filt      (filt[r][c]),
            .i_psum      (psum[r][c]),
            .o_feat      (feat[r][c+1]),
            .o_filt      (filt[r+1][c]),
            .o_psum      (psum[r][c+1])
        );
        end
    end
endmodule
