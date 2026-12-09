`timescale 1ns / 1ps

// XEM7320-A75T board top: FrontPanel (okHost) <-> two clock-crossing FIFOs <-> host_if.
// Board-specific (okHost, Xilinx primitives, XPM macros), so it lives outside the Makefile's
// rtl/ globs and builds only in Vivado with the FrontPanel HDL (build.tcl, ok_hdl.txt).
//
// Clocks. The 200 MHz board oscillator enters through one IBUFGDS + BUFG and feeds two clock
// generators: our MMCM, which makes clk_acc (1000 MHz / CLK_ACC_DIVIDE, default 47.6 MHz; 50 MHz
// misses timing in feat_addr_gen's address arithmetic) for host_if and the accelerator, and the DDR3 MIG (system clock "No Buffer",
// reference clock "Use System Clock"), which makes ui_clk (100 MHz) for its user interface.
// okClk (100.8 MHz, from okHost) runs the endpoints. okClk is asynchronous to both others;
// everything crossing it goes through an XPM FIFO or synchronizer. clk_acc and ui_clk share the
// oscillator but are treated as unrelated: they meet only inside mem_mig's async FIFOs, whose
// paths the XDC bounds with set_max_delay -datapath_only.
//
// Host interface (fpga/xem7320/board/ok_board.py):
//   block pipe-in  0x80   host_if's command words (host_stream.py), NOP-padded to whole blocks
//   block pipe-out 0xA0   host_if's output words; the host reads whole blocks only
//   wire-in  0x00 bit 0   reset, active high: FIFOs, host_if, mem_mig and the accelerator (not
//                         the MIG: DDR3 contents survive it)
//   wire-out 0x20         {ui_error, calib, halted, done, busy}, synchronized to okClk: halted,
//                         done, busy from host_if; calib = the MIG's init_calib_complete (memory
//                         requests wait in mem_mig until it is high); ui_error = mem_mig's
//                         o_ui_error (sticky until reset, never set with host_if)
//   wire-out 0x21         busy cycles: clk_acc cycles with busy high since reset, wraps at 2**32;
//                         the host reads it before and after a run and takes the difference
//   wire-out 0x22         active cycles: clk_acc cycles with host_if's o_active high (a command
//                         in progress, layer runs included), same counting as 0x21
//   wire-out 0x23         format version 0x00010001
//   wire-out 0x24         {ROWS, COLS, OUT_PORTS, ADDR_WIDTH}, one byte each
//   wire-out 0x25         {M0_WIDTH, MEM_AW, BLOCK_WORDS}, as 8/8/16-bit fields
//   wire-out 0x26         clk_acc frequency in Hz (integer)
// Pipe blocks are BLOCK_WORDS words; ep_ready asks for whole blocks only.
//
// Memory: host_if's memory port (2**MEM_AW 32-bit words, MEM_AW = 28: the board's 1 GiB DDR3)
// goes through mem_mig (async FIFOs clk_acc <-> ui_clk) to the MIG's native UI. The MIG's sys_rst
// is tied inactive, so it calibrates once after configuration and the wire-in reset leaves it and
// the DDR3 contents alone: weights written once with WR_M survive a reset; only reprogramming the
// FPGA loses them. The wire-in reset reaches mem_mig's two sides through one synchronizer per
// clock; it is a host pulse lasting milliseconds, so both sides are held in reset together.
//
// LEDs (active low, D1..D8): busy, done, halted, MIG calibrated, mem_mig ui_error, MMCM locked,
// okClk and clk_acc heartbeats.
module xem7320_top #(
    parameter int ROWS           = 4,
    parameter int COLS           = 4,
    parameter int ADDR_WIDTH     = 14,
    parameter int OUT_PORTS      = 1,
    parameter int M0_WIDTH       = 31,
    parameter int BLOCK_WORDS    = 256,
    parameter int MEM_AW         = 28,
    // clk_acc = 1000 MHz / CLK_ACC_DIVIDE (21: 47.6 MHz). Keep it 10..64: the XDC bounds the
    // clk_acc <-> ui_clk FIFO paths by ui_clk's 10 ns, which holds while clk_acc <= 100 MHz.
    parameter int CLK_ACC_DIVIDE = 21
) (
    input  logic [ 4:0] okUH,
    output logic [ 3:0] okHU,
    input  logic [ 3:0] okRSVD,
    inout  wire  [31:0] okUHU,
    inout  wire         okAA,
    input  logic        sys_clkp,
    input  logic        sys_clkn,
    output wire  [ 7:0] led,

    output logic [14:0] ddr3_addr,
    output logic [ 2:0] ddr3_ba,
    output logic        ddr3_cas_n,
    output logic [ 0:0] ddr3_ck_n,
    output logic [ 0:0] ddr3_ck_p,
    output logic [ 0:0] ddr3_cke,
    output logic        ddr3_ras_n,
    output logic        ddr3_reset_n,
    output logic        ddr3_we_n,
    inout  wire  [31:0] ddr3_dq,
    inout  wire  [ 3:0] ddr3_dqs_n,
    inout  wire  [ 3:0] ddr3_dqs_p,
    output logic [ 3:0] ddr3_dm,
    output logic [ 0:0] ddr3_odt
);
    localparam int DIN_DEPTH = 4 * BLOCK_WORDS;
    // Memory reads in flight: host_if's MEM_INFLIGHT and mem_mig's MAX_READS. DDR3 read latency
    // through mem_mig is tens of clk_acc cycles, so 4 left LOAD_M / READ_M waiting on it.
    localparam int MEM_READS = 16;
    localparam int DOUT_DEPTH = 4 * BLOCK_WORDS;

    // ---------------------------------------------------------------- FrontPanel
    wire          okClk;
    wire  [112:0] okHE;
    wire  [ 64:0] okEH;
    wire  [ 64:0] okEHx[9];

    okHost okHI (
        .okUH     (okUH),
        .okHU     (okHU),
        .okRSVD   (okRSVD),
        .okUHU    (okUHU),
        .okAA     (okAA),
        .okClk    (okClk),
        .okHE     (okHE),
        .okEH     (okEH),
        .dna      (),
        .dna_valid()
    );

    okWireOR #(.N(9)) u_wor (
        .okEH (okEH),
        .okEHx({okEHx[8], okEHx[7], okEHx[6], okEHx[5], okEHx[4], okEHx[3], okEHx[2],
                okEHx[1], okEHx[0]})
    );

    wire [31:0] ep00;
    okWireIn u_wi00 (
        .okHE      (okHE),
        .ep_addr   (8'h00),
        .ep_dataout(ep00)
    );

    wire [4:0] status_ok;
    okWireOut u_wo20 (
        .okHE     (okHE),
        .okEH     (okEHx[0]),
        .ep_addr  (8'h20),
        .ep_datain({27'b0, status_ok})
    );

    wire [31:0] cycles_ok;
    okWireOut u_wo21 (
        .okHE     (okHE),
        .okEH     (okEHx[3]),
        .ep_addr  (8'h21),
        .ep_datain(cycles_ok)
    );

    wire [31:0] active_ok;
    okWireOut u_wo22 (
        .okHE     (okHE),
        .okEH     (okEHx[4]),
        .ep_addr  (8'h22),
        .ep_datain(active_ok)
    );

    localparam int CLK_ACC_HZ = 1000000000 / CLK_ACC_DIVIDE;
    wire [31:0] params_version = 32'h0001_0001;
    wire [31:0] params_shape = {8'(ROWS), 8'(COLS), 8'(OUT_PORTS), 8'(ADDR_WIDTH)};
    wire [31:0] params_memory = {8'(M0_WIDTH), 8'(MEM_AW), 16'(BLOCK_WORDS)};
    wire [31:0] params_clk_hz = CLK_ACC_HZ;
    okWireOut u_wo23 (.okHE(okHE), .okEH(okEHx[5]), .ep_addr(8'h23), .ep_datain(params_version));
    okWireOut u_wo24 (.okHE(okHE), .okEH(okEHx[6]), .ep_addr(8'h24), .ep_datain(params_shape));
    okWireOut u_wo25 (.okHE(okHE), .okEH(okEHx[7]), .ep_addr(8'h25), .ep_datain(params_memory));
    okWireOut u_wo26 (.okHE(okHE), .okEH(okEHx[8]), .ep_addr(8'h26), .ep_datain(params_clk_hz));

    wire        pi_write;
    wire [31:0] pi_data;
    logic       pi_ready;
    okBTPipeIn u_pi (
        .okHE          (okHE),
        .okEH          (okEHx[1]),
        .ep_addr       (8'h80),
        .ep_write      (pi_write),
        .ep_blockstrobe(),
        .ep_dataout    (pi_data),
        .ep_ready      (pi_ready)
    );

    wire        po_read;
    wire [31:0] po_data;
    logic       po_ready;
    okBTPipeOut u_po (
        .okHE          (okHE),
        .okEH          (okEHx[2]),
        .ep_addr       (8'ha0),
        .ep_read       (po_read),
        .ep_blockstrobe(),
        .ep_datain     (po_data),
        .ep_ready      (po_ready)
    );

    // ---------------------------------------------------------------- clocks and resets
    wire sys_clk_ibuf;
    wire sys_clk;
    wire mmcm_fb;
    wire mmcm_fb_buf;
    wire clk_acc_unbuf;
    wire clk_acc;
    wire mmcm_locked;

    IBUFGDS u_sysclk (
        .I (sys_clkp),
        .IB(sys_clkn),
        .O (sys_clk_ibuf)
    );
    // One global buffer drives both our MMCM and the MIG's sys_clk_i (and, through it, the MIG's
    // IDELAYCTRL reference): the pin pair can feed only one input buffer.
    BUFG u_sysclk_buf (
        .I(sys_clk_ibuf),
        .O(sys_clk)
    );

    // 200 MHz x 5 = 1000 MHz VCO, / CLK_ACC_DIVIDE (21: 47.6 MHz).
    MMCME2_BASE #(
        .CLKIN1_PERIOD   (5.0),
        .CLKFBOUT_MULT_F (5.0),
        .CLKOUT0_DIVIDE_F(real'(CLK_ACC_DIVIDE)),
        .DIVCLK_DIVIDE   (1)
    ) u_mmcm (
        .CLKIN1   (sys_clk),
        .CLKFBIN  (mmcm_fb_buf),
        .CLKFBOUT (mmcm_fb),
        .CLKFBOUTB(),
        .CLKOUT0  (clk_acc_unbuf),
        .CLKOUT0B (),
        .CLKOUT1  (),
        .CLKOUT1B (),
        .CLKOUT2  (),
        .CLKOUT2B (),
        .CLKOUT3  (),
        .CLKOUT3B (),
        .CLKOUT4  (),
        .CLKOUT5  (),
        .CLKOUT6  (),
        .LOCKED   (mmcm_locked),
        .PWRDWN   (1'b0),
        .RST      (1'b0)
    );
    BUFG u_fb_buf (
        .I(mmcm_fb),
        .O(mmcm_fb_buf)
    );
    BUFG u_acc_buf (
        .I(clk_acc_unbuf),
        .O(clk_acc)
    );

    // okClk-domain reset from the wire-in; clk_acc-domain reset also waits for MMCM lock.
    logic ok_rst;
    assign ok_rst = ep00[0];

    // Each source gets its own synchronizer (no logic in front of one); the OR is registered.
    wire  wire_rst_acc;
    wire  unlocked_acc;
    logic acc_rst;
    xpm_cdc_single #(
        .DEST_SYNC_FF (4),
        .SRC_INPUT_REG(1)
    ) u_wire_rst (
        .src_clk (okClk),
        .src_in  (ep00[0]),
        .dest_clk(clk_acc),
        .dest_out(wire_rst_acc)
    );
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF   (4),
        .RST_ACTIVE_HIGH(1)
    ) u_lock_rst (
        .src_arst (!mmcm_locked),
        .dest_clk (clk_acc),
        .dest_arst(unlocked_acc)
    );
    always_ff @(posedge clk_acc) acc_rst <= wire_rst_acc || unlocked_acc;

    // ---------------------------------------------------------------- FIFOs
    wire [31:0] din_dout;
    wire        din_empty;
    wire        din_prog_full;
    wire        din_rd;
    wire        din_wr_busy;
    xpm_fifo_async #(
        .FIFO_MEMORY_TYPE ("auto"),
        .FIFO_WRITE_DEPTH (DIN_DEPTH),
        .WRITE_DATA_WIDTH (32),
        .READ_DATA_WIDTH  (32),
        .READ_MODE        ("fwft"),
        .FIFO_READ_LATENCY(0),
        .PROG_FULL_THRESH (DIN_DEPTH - BLOCK_WORDS - 16),
        .CDC_SYNC_STAGES  (2)
    ) u_din_fifo (
        .rst          (ok_rst),
        .wr_clk       (okClk),
        .wr_en        (pi_write),
        .din          (pi_data),
        .prog_full    (din_prog_full),
        .wr_rst_busy  (din_wr_busy),
        .rd_clk       (clk_acc),
        .rd_en        (din_rd),
        .dout         (din_dout),
        .empty        (din_empty),
        .sleep        (1'b0),
        .injectsbiterr(1'b0),
        .injectdbiterr(1'b0)
    );

    wire [31:0] dout_din;
    wire        dout_wr;
    wire        dout_full;
    wire        dout_wr_busy;
    wire        dout_prog_empty;
    xpm_fifo_async #(
        .FIFO_MEMORY_TYPE ("auto"),
        .FIFO_WRITE_DEPTH (DOUT_DEPTH),
        .WRITE_DATA_WIDTH (32),
        .READ_DATA_WIDTH  (32),
        .READ_MODE        ("std"),
        .FIFO_READ_LATENCY(1),
        .PROG_EMPTY_THRESH(BLOCK_WORDS - 1),
        .CDC_SYNC_STAGES  (2)
    ) u_dout_fifo (
        .rst          (acc_rst),
        .wr_clk       (clk_acc),
        .wr_en        (dout_wr),
        .din          (dout_din),
        .full         (dout_full),
        .wr_rst_busy  (dout_wr_busy),
        .rd_clk       (okClk),
        .rd_en        (po_read),
        .dout         (po_data),
        .prog_empty   (dout_prog_empty),
        .sleep        (1'b0),
        .injectsbiterr(1'b0),
        .injectdbiterr(1'b0)
    );

    always_ff @(posedge okClk) begin
        pi_ready <= !din_prog_full && !din_wr_busy && !ok_rst;
        po_ready <= !dout_prog_empty && !ok_rst;
    end

    // ---------------------------------------------------------------- accelerator domain
    logic in_ready;
    logic out_valid;
    logic busy;
    logic done;
    logic halted;
    logic active;
    wire [31:0] busy_cycles;
    wire [31:0] active_cycles;

    logic              mem_req_valid;
    logic              mem_req_we;
    logic [MEM_AW-1:0] mem_req_addr;
    logic [      31:0] mem_req_wdata;
    logic              mem_req_ready;
    logic              mem_rsp_valid;
    logic [      31:0] mem_rsp_data;

    assign din_rd  = in_ready && !din_empty;
    assign dout_wr = out_valid && !dout_full && !dout_wr_busy;

    host_if #(
        .ROWS        (ROWS),
        .COLS        (COLS),
        .ADDR_WIDTH  (ADDR_WIDTH),
        .OUT_PORTS   (OUT_PORTS),
        .M0_WIDTH    (M0_WIDTH),
        .MEM_AW      (MEM_AW),
        .MEM_INFLIGHT(MEM_READS)
    ) u_host (
        .clk            (clk_acc),
        .nrst           (!acc_rst),
        .i_in_valid     (!din_empty),
        .i_in_data      (din_dout),
        .o_in_ready     (in_ready),
        .o_out_valid    (out_valid),
        .o_out_data     (dout_din),
        .i_out_ready    (!dout_full && !dout_wr_busy),
        .o_mem_req_valid(mem_req_valid),
        .o_mem_req_we   (mem_req_we),
        .o_mem_req_addr (mem_req_addr),
        .o_mem_req_wdata(mem_req_wdata),
        .i_mem_req_ready(mem_req_ready),
        .i_mem_rsp_valid(mem_rsp_valid),
        .i_mem_rsp_data (mem_rsp_data),
        .o_busy         (busy),
        .o_done         (done),
        .o_halted       (halted),
        .o_active       (active),
        .o_busy_cycles  (busy_cycles),
        .o_active_cycles(active_cycles)
    );

    // ---------------------------------------------------------------- memory
    wire          ui_clk;
    wire          ui_clk_sync_rst;
    wire          calib;
    wire          ui_error;
    wire  [ 28:0] app_addr;
    wire  [  2:0] app_cmd;
    wire          app_en;
    wire          app_rdy;
    wire  [255:0] app_wdf_data;
    wire  [ 31:0] app_wdf_mask;
    wire          app_wdf_wren;
    wire          app_wdf_end;
    wire          app_wdf_rdy;
    wire  [255:0] app_rd_data;
    wire          app_rd_data_valid;

    // The wire-in reset on ui_clk (its own synchronizer, as for clk_acc), ORed with the MIG's
    // ui_clk_sync_rst and registered.
    wire          wire_rst_ui;
    logic         ui_rst;
    xpm_cdc_single #(
        .DEST_SYNC_FF (4),
        .SRC_INPUT_REG(1)
    ) u_wire_rst_ui (
        .src_clk (okClk),
        .src_in  (ep00[0]),
        .dest_clk(ui_clk),
        .dest_out(wire_rst_ui)
    );
    always_ff @(posedge ui_clk) ui_rst <= wire_rst_ui || ui_clk_sync_rst;

    mem_mig #(
        .MEM_AW        (MEM_AW),
        .APP_ADDR_WIDTH(29),
        .MAX_READS     (MEM_READS)
    ) u_mem (
        .clk                (clk_acc),
        .nrst               (!acc_rst),
        .i_mem_req_valid    (mem_req_valid),
        .i_mem_req_we       (mem_req_we),
        .i_mem_req_addr     (mem_req_addr),
        .i_mem_req_wdata    (mem_req_wdata),
        .o_mem_req_ready    (mem_req_ready),
        .o_mem_rsp_valid    (mem_rsp_valid),
        .o_mem_rsp_data     (mem_rsp_data),
        .ui_clk             (ui_clk),
        .ui_nrst            (!ui_rst),
        .i_calib_done       (calib),
        .o_app_addr         (app_addr),
        .o_app_cmd          (app_cmd),
        .o_app_en           (app_en),
        .i_app_rdy          (app_rdy),
        .o_app_wdf_data     (app_wdf_data),
        .o_app_wdf_mask     (app_wdf_mask),
        .o_app_wdf_wren     (app_wdf_wren),
        .o_app_wdf_end      (app_wdf_end),
        .i_app_wdf_rdy      (app_wdf_rdy),
        .i_app_rd_data      (app_rd_data),
        .i_app_rd_data_valid(app_rd_data_valid),
        .o_ui_error         (ui_error)
    );

    // DDR3 MIG (project IP mig_7series_0, from fpga/xem7320/project/ip/mig_a.prj). sys_rst (active
    // low) is tied inactive: the MIG resets only at configuration, never from the host.
    // Self-refresh, refresh and ZQ requests are left to the controller (tied 0).
    mig_7series_0 u_mig (
        .ddr3_addr          (ddr3_addr),
        .ddr3_ba            (ddr3_ba),
        .ddr3_cas_n         (ddr3_cas_n),
        .ddr3_ck_n          (ddr3_ck_n),
        .ddr3_ck_p          (ddr3_ck_p),
        .ddr3_cke           (ddr3_cke),
        .ddr3_ras_n         (ddr3_ras_n),
        .ddr3_reset_n       (ddr3_reset_n),
        .ddr3_we_n          (ddr3_we_n),
        .ddr3_dq            (ddr3_dq),
        .ddr3_dqs_n         (ddr3_dqs_n),
        .ddr3_dqs_p         (ddr3_dqs_p),
        .init_calib_complete(calib),
        .ddr3_dm            (ddr3_dm),
        .ddr3_odt           (ddr3_odt),
        .app_addr           (app_addr),
        .app_cmd            (app_cmd),
        .app_en             (app_en),
        .app_wdf_data       (app_wdf_data),
        .app_wdf_end        (app_wdf_end),
        .app_wdf_wren       (app_wdf_wren),
        .app_rd_data        (app_rd_data),
        .app_rd_data_end    (),
        .app_rd_data_valid  (app_rd_data_valid),
        .app_rdy            (app_rdy),
        .app_wdf_rdy        (app_wdf_rdy),
        .app_sr_req         (1'b0),
        .app_ref_req        (1'b0),
        .app_zq_req         (1'b0),
        .app_sr_active      (),
        .app_ref_ack        (),
        .app_zq_ack         (),
        .ui_clk             (ui_clk),
        .ui_clk_sync_rst    (ui_clk_sync_rst),
        .app_wdf_mask       (app_wdf_mask),
        .sys_clk_i          (sys_clk),
        .sys_rst            (1'b1)
    );

    // ---------------------------------------------------------------- status to okClk
    // Independent levels, each read on its own by the host: no bus coherence needed.
    xpm_cdc_array_single #(
        .DEST_SYNC_FF (2),
        .SRC_INPUT_REG(1),
        .WIDTH        (3)
    ) u_status_cdc (
        .src_clk (clk_acc),
        .src_in  ({halted, done, busy}),
        .dest_clk(okClk),
        .dest_out(status_ok[2:0])
    );
    xpm_cdc_array_single #(
        .DEST_SYNC_FF (2),
        .SRC_INPUT_REG(1),
        .WIDTH        (2)
    ) u_mem_status_cdc (
        .src_clk (ui_clk),
        .src_in  ({ui_error, calib}),
        .dest_clk(okClk),
        .dest_out(status_ok[4:3])
    );

    xpm_cdc_gray #(
        .DEST_SYNC_FF(2),
        .WIDTH       (32)
    ) u_cycles_cdc (
        .src_clk     (clk_acc),
        .src_in_bin  (busy_cycles),
        .dest_clk    (okClk),
        .dest_out_bin(cycles_ok)
    );

    xpm_cdc_gray #(
        .DEST_SYNC_FF(2),
        .WIDTH       (32)
    ) u_active_cdc (
        .src_clk     (clk_acc),
        .src_in_bin  (active_cycles),
        .dest_clk    (okClk),
        .dest_out_bin(active_ok)
    );

    // ---------------------------------------------------------------- LEDs
    logic [25:0] reg_beat_ok;
    logic [24:0] reg_beat_acc;
    always_ff @(posedge okClk) reg_beat_ok <= reg_beat_ok + 1'b1;
    always_ff @(posedge clk_acc) reg_beat_acc <= reg_beat_acc + 1'b1;

    logic [7:0] led_on;
    assign led_on = {reg_beat_acc[24], reg_beat_ok[25], mmcm_locked, status_ok};
    for (genvar i = 0; i < 8; i++) begin : g_led
        assign led[i] = led_on[i] ? 1'b0 : 1'bz;
    end
endmodule
