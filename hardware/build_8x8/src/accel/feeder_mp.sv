`timescale 1ns / 1ps

// Multiport operand feeder top. Instantiates one address
// generator and one multiport scratchpad per operand side, and turns each lane's pop strobe into a
// one-cycle-delayed (valid, data) pair the array can consume directly.
//
// A pop at T is the lane's i_adv into the address generator and, in the same cycle, the spad's read
// address for that lane (o_addr is a function of registered generator state only, so it is stable
// before the pop takes effect). The lane's {o_*_valid, o_*} must appear at T+1. Popping an invalid
// (padding or edge) step still advances the lane and its address may be raw garbage, but the valid
// at T+1 is 0, so nothing downstream reads it.
//
// External write ports allow host_if to load the feature and filter scratchpads.
module feeder_mp #(
    parameter int ROWS       = 4,
    parameter int COLS       = 4,
    parameter int DATA_WIDTH = 8,
    parameter int ADDR_WIDTH = 10
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t i_cfg,

    input logic i_pix_first,
    input logic i_pix_next,
    input logic i_ch_first,
    input logic i_ch_next,
    input logic i_rewind,

    input logic [ROWS-1:0] i_feat_pop,
    input logic [COLS-1:0] i_filt_pop,

    output logic [ROWS-1:0][DATA_WIDTH-1:0] o_feat,
    output logic [ROWS-1:0]                 o_feat_valid,
    output logic [COLS-1:0][DATA_WIDTH-1:0] o_filt,
    output logic [COLS-1:0]                 o_filt_valid,

    input logic i_feat_wen,
    input logic [ADDR_WIDTH-1:0] i_feat_waddr,
    input logic [DATA_WIDTH-1:0] i_feat_wdata,
    input logic i_filt_wen,
    input logic [ADDR_WIDTH-1:0] i_filt_waddr,
    input logic [DATA_WIDTH-1:0] i_filt_wdata
);
    // Part D: feeder_mp. Tie the weight generator's strides to the KCRS layout, instantiate the
    // two address generators and the two scratchpads, drive o_feat/o_filt, and register the
    // pop-qualified valid bits. Keep the instance names u_feat_gen, u_filt_gen, u_spad_feat and
    // u_spad_filt: the testbench preloads u_spad_feat.mem and u_spad_filt.mem by name.

    // Multiport weight layout is KCRS.
    logic [ADDR_WIDTH-1:0] filt_lane_stride;
    logic [ADDR_WIDTH-1:0] filt_step_stride;
    assign filt_lane_stride = ADDR_WIDTH'(i_cfg.crs);
    assign filt_step_stride = ADDR_WIDTH'(1);

    logic [ROWS-1:0][ADDR_WIDTH-1:0] feat_addr;
    logic [ROWS-1:0]                 feat_valid;
    logic [ROWS-1:0][DATA_WIDTH-1:0] feat_rdata;

    logic [COLS-1:0][ADDR_WIDTH-1:0] filt_addr;
    logic [COLS-1:0]                 filt_valid;
    logic [COLS-1:0][DATA_WIDTH-1:0] filt_rdata;

    feat_addr_gen #(
        .ROWS(ROWS),
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_feat_gen (
        .clk(clk),
        .nrst(nrst),
        .i_cfg(i_cfg),
        .i_pix_first(i_pix_first),
        .i_pix_next(i_pix_next),
        .i_adv(i_feat_pop),
        .o_addr(feat_addr),
        .o_valid(feat_valid)
    );


    filt_addr_gen #(
        .COLS(COLS),
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_filt_gen (
        .clk(clk),
        .nrst(nrst),
        .i_cfg(i_cfg),
        .i_lane_stride(filt_lane_stride),
        .i_step_stride(filt_step_stride),
        .i_ch_first(i_ch_first),
        .i_ch_next(i_ch_next),
        .i_rewind(i_rewind),
        .i_adv(i_filt_pop),
        .o_addr(filt_addr),
        .o_valid(filt_valid)
    );

    spad_mp #(
        .WRITE_PORTS(1),
        .READ_PORTS(ROWS),
        .DATA_WIDTH(DATA_WIDTH),
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_spad_feat (
        .clk(clk),
        .r_addr(feat_addr),
        .r_data(feat_rdata),
        .wen(i_feat_wen),
        .w_addr(i_feat_waddr),
        .w_data(i_feat_wdata)
    );

    spad_mp #(
        .WRITE_PORTS(1),
        .READ_PORTS(COLS),
        .DATA_WIDTH(DATA_WIDTH),
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_spad_filt (
        .clk(clk),
        .r_addr(filt_addr),
        .r_data(filt_rdata),
        .wen(i_filt_wen),
        .w_addr(i_filt_waddr),
        .w_data(i_filt_wdata)
    );

    assign o_feat = feat_rdata;
    assign o_filt = filt_rdata;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            o_feat_valid <= '0;
            o_filt_valid <= '0;
        end else begin
            o_feat_valid <= i_feat_pop & feat_valid;
            o_filt_valid <= i_filt_pop & filt_valid;
        end
    end
endmodule
