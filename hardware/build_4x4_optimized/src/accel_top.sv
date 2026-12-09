`timescale 1ns / 1ps

// Accelerator top level: runs one convolution or fully-connected layer per start pulse.
//
// Besides the layer config, start, busy and done, the top exposes each scratchpad's spare port:
// one write port into the input and weight scratchpads (inside the feeder) and into the two
// channel buffers, u_spad_bias (one signed ACCU_WIDTH-bit bias per output channel) and
// u_spad_quant (one {sh, m0} per output channel, sh in the top 6 bits), and the read port of the
// output scratchpad, whose data arrives one cycle after i_out_raddr. Nothing here arbitrates
// them: loads and reads are only meaningful while o_busy is low (host_if enforces this). When
// o_done pulses, every output of the layer has been written to u_spad_out, NCHW, as
// ACCU_WIDTH-bit entries: acc + bias in RAW32, the requantized value in REQUANT and REQUANT_RELU
// (i_cfg.out_mode, see output_stage).
//
// The output stage adds two cycles between a drain cycle and its write, so o_done is the
// controller's done delayed by two cycles, and o_busy stays high until then.
//
// The instance names u_feeder, u_core, u_ctrl, u_router, u_ostage, u_spad_bias, u_spad_quant and
// u_spad_out are part of the interface: a testbench may still preload and read the scratchpads
// through them, with the load ports tied off.
module accel_top #(
    parameter int ROWS          = 4,
    parameter int COLS          = 4,
    parameter int DATA_WIDTH    = 8,
    parameter int ACCU_WIDTH    = 32,
    parameter int ADDR_WIDTH    = 10,
    // Write ports on the output scratchpad. The default, ROWS, drains one column per cycle;
    // fewer ports drain each column over ceil(ROWS / OUT_PORTS) cycles (accel_ctrl SHIFT).
    parameter int OUT_PORTS     = ROWS,
    // Width of the requant multiplier m0, and the depth of the two channel buffers,
    // 2**CH_ADDR_WIDTH output channels.
    parameter int M0_WIDTH      = 16,
    parameter int CH_ADDR_WIDTH = 8,

    localparam int GROUPS   = (ROWS + OUT_PORTS - 1) / OUT_PORTS,
    localparam int GW       = GROUPS > 1 ? $clog2(GROUPS) : 1,
    localparam int SH_WIDTH = 6
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::layer_cfg_t i_cfg,
    input logic                  i_start,

    output logic o_busy,
    output logic o_done,

    // Scratchpad loads, one entry per cycle each.
    input logic                         i_feat_wen,
    input logic [       ADDR_WIDTH-1:0] i_feat_waddr,
    input logic [       DATA_WIDTH-1:0] i_feat_wdata,
    input logic                         i_filt_wen,
    input logic [       ADDR_WIDTH-1:0] i_filt_waddr,
    input logic [       DATA_WIDTH-1:0] i_filt_wdata,
    // Channel-buffer loads, sharing one address.
    input logic                         i_bias_wen,
    input logic [       ACCU_WIDTH-1:0] i_bias_wdata,
    input logic                         i_quant_wen,
    input logic [SH_WIDTH+M0_WIDTH-1:0] i_quant_wdata,
    input logic [    CH_ADDR_WIDTH-1:0] i_ch_waddr,

    // Output readback: o_out_rdata is the entry at i_out_raddr one cycle earlier.
    input  logic [ADDR_WIDTH-1:0] i_out_raddr,
    output logic [ACCU_WIDTH-1:0] o_out_rdata
);
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;
    localparam int L = 2;  // output stage latency

    // Tile strobes, controller -> feeder and router.
    logic                                         pix_first;
    logic                                         pix_next;
    logic                                         ch_first;
    logic                                         ch_next;
    logic                                         rewind;

    // Independent output-router tile strobes.
    logic rt_pix_first;
    logic rt_pix_next;
    logic rt_ch_first;
    logic rt_ch_next;

    // Pops, controller -> feeder.
    logic        [      ROWS-1:0]                 feat_pop;
    logic        [      COLS-1:0]                 filt_pop;

    // Operands, feeder -> array edge.
    logic        [      ROWS-1:0][DATA_WIDTH-1:0] feat;
    logic        [      ROWS-1:0]                 feat_valid;
    logic        [      COLS-1:0][DATA_WIDTH-1:0] filt;
    logic        [      COLS-1:0]                 filt_valid;

    // Broadcast PE controls, controller -> array.
    logic                                         pe_pipeline_en;
    logic                                         pe_pipeline_clr;
    logic                                         pe_accu_clr;
    logic                                         pe_shift_load;
    logic                                         pe_shift_en;

    // Drain, array and controller -> router -> output scratchpad.
    logic signed [      ROWS-1:0][ACCU_WIDTH-1:0] psum;
    logic                                         drain;
    logic        [        FW-1:0]                 drain_k;
    logic        [        GW-1:0]                 row_grp;
    logic                                         pix_last;
    logic        [ OUT_PORTS-1:0]                 rt_wen;
    logic        [ OUT_PORTS-1:0][ADDR_WIDTH-1:0] rt_waddr;
    logic        [ OUT_PORTS-1:0][ACCU_WIDTH-1:0] rt_wdata;

    // Channel buffers -> output stage, read at the drain column's output channel.
    logic        [ACCU_WIDTH-1:0]                 bias;
    logic        [  M0_WIDTH-1:0]                 m0;
    logic        [  SH_WIDTH-1:0]                 sh;

    // Output stage -> output scratchpad.
    logic        [ OUT_PORTS-1:0]                 out_wen;
    logic        [ OUT_PORTS-1:0][ADDR_WIDTH-1:0] out_waddr;
    logic        [ OUT_PORTS-1:0][ACCU_WIDTH-1:0] out_wdata;
    logic                                         ctrl_busy;
    logic                                         ctrl_done;

    feeder_mp #(
        .ROWS      (ROWS),
        .COLS      (COLS),
        .DATA_WIDTH(DATA_WIDTH),
        .ADDR_WIDTH(ADDR_WIDTH)
    ) u_feeder (
        .clk         (clk),
        .nrst        (nrst),
        .i_cfg       (i_cfg),
        .i_pix_first (pix_first),
        .i_pix_next  (pix_next),
        .i_ch_first  (ch_first),
        .i_ch_next   (ch_next),
        .i_rewind    (rewind),
        .i_feat_pop  (feat_pop),
        .i_filt_pop  (filt_pop),
        .o_feat      (feat),
        .o_feat_valid(feat_valid),
        .o_filt      (filt),
        .o_filt_valid(filt_valid),
        .i_feat_wen  (i_feat_wen),
        .i_feat_waddr(i_feat_waddr),
        .i_feat_wdata(i_feat_wdata),
        .i_filt_wen  (i_filt_wen),
        .i_filt_waddr(i_filt_waddr),
        .i_filt_wdata(i_filt_wdata)
    );

    systolic_array_core #(
        .ROWS      (ROWS),
        .COLS      (COLS),
        .DATA_WIDTH(DATA_WIDTH),
        .ACCU_WIDTH(ACCU_WIDTH)
    ) u_core (
        .clk            (clk),
        .nrst           (nrst),
        .pe_pipeline_en (pe_pipeline_en),
        .pe_pipeline_clr(pe_pipeline_clr),
        .pe_accu_clr    (pe_accu_clr),
        .pe_shift_load  (pe_shift_load),
        .pe_shift_en    (pe_shift_en),
        .i_feat_valid   (feat_valid),
        .i_filt_valid   (filt_valid),
        .i_feat         (feat),
        .i_filt         (filt),
        .o_psum         (psum)
    );

    accel_ctrl #(
        .ROWS     (ROWS),
        .COLS     (COLS),
        .OUT_PORTS(OUT_PORTS)
    ) u_ctrl (
        .clk            (clk),
        .nrst           (nrst),
        .i_cfg          (i_cfg),
        .i_start        (i_start),
        .i_pix_last     (pix_last),
        .o_busy         (ctrl_busy),
        .o_done         (ctrl_done),
        .o_pix_first    (pix_first),
        .o_pix_next     (pix_next),
        .o_ch_first     (ch_first),
        .o_ch_next      (ch_next),
        .o_rewind       (rewind),
        .o_rt_pix_first (rt_pix_first),
        .o_rt_pix_next  (rt_pix_next),
        .o_rt_ch_first  (rt_ch_first),
        .o_rt_ch_next   (rt_ch_next),
        .o_feat_pop     (feat_pop),
        .o_filt_pop     (filt_pop),
        .pe_pipeline_en (pe_pipeline_en),
        .pe_pipeline_clr(pe_pipeline_clr),
        .pe_accu_clr    (pe_accu_clr),
        .pe_shift_load  (pe_shift_load),
        .pe_shift_en    (pe_shift_en),
        .o_drain        (drain),
        .o_k            (drain_k),
        .o_row_grp      (row_grp)
    );

    output_router #(
        .ROWS      (ROWS),
        .COLS      (COLS),
        .ACCU_WIDTH(ACCU_WIDTH),
        .ADDR_WIDTH(ADDR_WIDTH),
        .OUT_PORTS (OUT_PORTS)
    ) u_router (
        .clk        (clk),
        .nrst       (nrst),
        .i_cfg      (i_cfg),
        .i_pix_first(rt_pix_first),
        .i_pix_next (rt_pix_next),
        .i_ch_first (rt_ch_first),
        .i_ch_next  (rt_ch_next),
        .i_drain    (drain),
        .i_k        (drain_k),
        .i_row_grp  (row_grp),
        .i_psum     (psum),
        .o_wen      (rt_wen),
        .o_waddr    (rt_waddr),
        .o_wdata    (rt_wdata),
        .o_pix_last (pix_last)
    );

    // One bias and one {sh, m0} per output channel, read on the drain cycle at o_k; the data
    // arrives a cycle later, which the output stage's R0 absorbs. The write ports are the
    // channel-buffer loads.
    spad_mp #(
        .WRITE_PORTS(1),
        .READ_PORTS (1),
        .DATA_WIDTH (ACCU_WIDTH),
        .ADDR_WIDTH (CH_ADDR_WIDTH)
    ) u_spad_bias (
        .clk   (clk),
        .r_addr(drain_k[CH_ADDR_WIDTH-1:0]),
        .r_data(bias),
        .wen   (i_bias_wen),
        .w_addr(i_ch_waddr),
        .w_data(i_bias_wdata)
    );

    spad_mp #(
        .WRITE_PORTS(1),
        .READ_PORTS (1),
        .DATA_WIDTH (SH_WIDTH + M0_WIDTH),
        .ADDR_WIDTH (CH_ADDR_WIDTH)
    ) u_spad_quant (
        .clk   (clk),
        .r_addr(drain_k[CH_ADDR_WIDTH-1:0]),
        .r_data({sh, m0}),
        .wen   (i_quant_wen),
        .w_addr(i_ch_waddr),
        .w_data(i_quant_wdata)
    );

    output_stage #(
        .OUT_PORTS (OUT_PORTS),
        .ACCU_WIDTH(ACCU_WIDTH),
        .ADDR_WIDTH(ADDR_WIDTH),
        .M0_WIDTH  (M0_WIDTH)
    ) u_ostage (
        .clk       (clk),
        .nrst      (nrst),
        .i_out_mode(i_cfg.out_mode),
        .i_wen     (rt_wen),
        .i_waddr   (rt_waddr),
        .i_wdata   (rt_wdata),
        .i_bias    (bias),
        .i_m0      (m0),
        .i_sh      (sh),
        .o_wen     (out_wen),
        .o_waddr   (out_waddr),
        .o_wdata   (out_wdata)
    );

    // OUT_PORTS write ports from the output stage; the read port is the output readback.
    spad_mp #(
        .WRITE_PORTS(OUT_PORTS),
        .READ_PORTS (1),
        .DATA_WIDTH (ACCU_WIDTH),
        .ADDR_WIDTH (ADDR_WIDTH)
    ) u_spad_out (
        .clk   (clk),
        .r_addr(i_out_raddr),
        .r_data(o_out_rdata),
        .wen   (out_wen),
        .w_addr(out_waddr),
        .w_data(out_wdata)
    );

    // The controller's done follows the cycle of the last drain write; that write reaches
    // u_spad_out L cycles later, so done is delayed by L. Busy rises with the controller's and
    // stays high until the delayed done has pulsed.
    logic [L-1:0] reg_done_dly;
    logic [L-1:0] reg_busy_dly;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_done_dly <= '0;
            reg_busy_dly <= '0;
        end else begin
            reg_done_dly <= {reg_done_dly[L-2:0], ctrl_done};
            reg_busy_dly <= {reg_busy_dly[L-2:0], ctrl_busy};
        end
    end

    assign o_done = reg_done_dly[L-1];
    assign o_busy = ctrl_busy || |reg_busy_dly;

    // Range guard, simulation only: the channel buffers hold 2**CH_ADDR_WIDTH channels, and a
    // layer with more aliases silently. The golden model refuses such a layer.
    // synopsys translate_off
    // Yosys-parsed code (host_if, the FPGA shell) sizes the config as CFG_FIELDS fields, since
    // yosys cannot take $bits of a type; a field added to layer_cfg_t must bump CFG_FIELDS.
    initial begin
        if ($bits(accel_pkg::layer_cfg_t) != accel_pkg::CFG_FIELDS * FW) begin
            $fatal(1, "accel_top: layer_cfg_t is %0d bits, CFG_FIELDS * %0d is %0d",
                   $bits(accel_pkg::layer_cfg_t), FW, accel_pkg::CFG_FIELDS * FW);
        end
    end

    always @(posedge clk) begin
        if (nrst && i_start && int'(i_cfg.k) > (1 << CH_ADDR_WIDTH)) begin
            $error("accel_top: K = %0d exceeds the %0d-entry channel buffers", i_cfg.k,
                   1 << CH_ADDR_WIDTH);
        end
    end
    // synopsys translate_on
endmodule
