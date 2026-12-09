`timescale 1ns / 1ps

// host_if's memory port (clk domain) on a Xilinx 7-series MIG native UI (ui_clk domain), for the
// XEM7320's DDR3 (x32, BL8, 4:1, so one app command moves one 256-bit burst of eight 32-bit
// words).
//
// Addressing. host_if addresses 32-bit words. The MIG's app_addr counts DQ-width (32-bit) columns
// and one BL8 burst covers 8 of them, so app_addr steps by 8 per burst and its low 3 bits are 0.
// Word address w is therefore burst {w[MEM_AW-1:3], 3'b000} (zero-extended to APP_ADDR_WIDTH; the
// MIG's top bit is the rank, 0 for the board's single rank), lane w[2:0] of the 256-bit burst,
// bytes 4*w[2:0] .. 4*w[2:0]+3 of app_wdf_data / app_rd_data.
//
// Path. A request {we, addr, wdata} enters an async FIFO (clk -> ui_clk); o_mem_req_ready is that
// FIFO not full. On ui_clk, once i_calib_done is high, the FIFO head becomes one app command:
//   - write: the word replicated into all lanes, app_wdf_mask enabling only its lane's 4 bytes
//     (mask bit 1 = byte not written). The data beat is offered first (app_wdf_wren with
//     app_wdf_end, a single beat at 4:1) and the command is offered only in the cycle the data is
//     taken or after, so data never trails its command;
//   - read: the command is offered only if the tag FIFO has room; when it is taken, the word's
//     lane is pushed into the tag FIFO (ui_clk, in request order).
// The MIG returns read bursts in request order (ORDERING NORM), one app_rd_data_valid each, with
// no backpressure. Each one pops the oldest tag, selects that lane, and pushes the 32-bit word
// into the response async FIFO (ui_clk -> clk), whose read side drives o_mem_rsp_valid/data one
// word per clk cycle: host_if takes responses without backpressure, so a word is popped the cycle
// it is shown.
//
// Why neither the tag FIFO nor the response FIFO can overflow: the host keeps at most MAX_READS
// reads outstanding, counted from the cycle its read request is taken to the cycle its response
// arrives (so MAX_READS must be >= host_if's MEM_INFLIGHT). Every read between those two points
// sits in exactly one place: the request FIFO, the MIG (with its tag in the tag FIFO), or the
// response FIFO. So the tag FIFO and the response FIFO each hold at most MAX_READS entries, and
// both are MAX_READS deep rounded up to a power of 2. The response FIFO's writer sees the
// reader's pointer late (two ui_clk synchronizer flops after the pop), but a pop frees a slot
// for the host's next read, and that read reaches the response FIFO only after crossing the
// request FIFO's own two-flop synchronizer, being taken by the MIG and spending the MIG's read
// latency there: by then the writer has seen the pop. The tag FIFO's room check is kept anyway,
// so a misbehaving host stalls instead of losing tags.
// o_ui_error (ui_clk, sticky until reset) records a response pushed into a full response FIFO or
// a read burst with no tag: neither happens with host_if.
//
// Resets: nrst (clk) and ui_nrst (ui_clk) are active-low and synchronous; hold both low together.
module mem_mig #(
    parameter int MEM_AW         = 28,
    parameter int APP_ADDR_WIDTH = 29,
    parameter int REQ_DEPTH      = 16,
    parameter int MAX_READS      = 16
) (
    input logic clk,
    input logic nrst,

    input  logic              i_mem_req_valid,
    input  logic              i_mem_req_we,
    input  logic [MEM_AW-1:0] i_mem_req_addr,
    input  logic [      31:0] i_mem_req_wdata,
    output logic              o_mem_req_ready,
    output logic              o_mem_rsp_valid,
    output logic [      31:0] o_mem_rsp_data,

    input logic ui_clk,
    input logic ui_nrst,
    input logic i_calib_done,

    output logic [APP_ADDR_WIDTH-1:0] o_app_addr,
    output logic [               2:0] o_app_cmd,
    output logic                      o_app_en,
    input  logic                      i_app_rdy,
    output logic [             255:0] o_app_wdf_data,
    output logic [              31:0] o_app_wdf_mask,
    output logic                      o_app_wdf_wren,
    output logic                      o_app_wdf_end,
    input  logic                      i_app_wdf_rdy,
    input  logic [             255:0] i_app_rd_data,
    input  logic                      i_app_rd_data_valid,

    output logic o_ui_error
);
    localparam int REQ_W = 1 + MEM_AW + 32;
    localparam int TAG_DEPTH = 2 ** $clog2(MAX_READS);  // >= MAX_READS, a power of 2
    localparam int TAG_AW = $clog2(TAG_DEPTH);
    localparam int RSP_DEPTH = TAG_DEPTH;
    localparam logic [2:0] CMD_WRITE = 3'b000;
    localparam logic [2:0] CMD_READ = 3'b001;

    // Request FIFO, clk -> ui_clk.
    logic              req_full;
    logic              req_empty;
    logic              req_pop;
    logic [ REQ_W-1:0] req_head;
    logic              h_we;
    logic [MEM_AW-1:0] h_addr;
    logic [      31:0] h_wdata;

    assign o_mem_req_ready = !req_full;

    async_fifo #(
        .WIDTH(REQ_W),
        .DEPTH(REQ_DEPTH)
    ) u_req_fifo (
        .wclk      (clk),
        .wnrst     (nrst),
        .i_wr_en   (i_mem_req_valid && o_mem_req_ready),
        .i_wr_data ({i_mem_req_we, i_mem_req_addr, i_mem_req_wdata}),
        .o_wr_full (req_full),
        .rclk      (ui_clk),
        .rnrst     (ui_nrst),
        .i_rd_en   (req_pop),
        .o_rd_data (req_head),
        .o_rd_empty(req_empty)
    );

    assign {h_we, h_addr, h_wdata} = req_head;

    // App commands (ui_clk).
    logic            go;
    logic            reg_wdf_done;  // the head write's data beat has been taken
    logic            tag_full;
    logic            tag_empty;
    logic [     2:0] reg_tag                                                    [TAG_DEPTH];
    logic [TAG_AW:0] reg_tag_wp;
    logic [TAG_AW:0] reg_tag_rp;
    logic [     2:0] rd_lane;

    assign go             = !req_empty && i_calib_done;
    assign o_app_wdf_wren = go && h_we && !reg_wdf_done;
    assign o_app_wdf_end  = o_app_wdf_wren;
    assign o_app_wdf_data = {8{h_wdata}};
    assign o_app_wdf_mask = ~(32'hf << {h_addr[2:0], 2'b00});
    assign o_app_en       = go && (h_we ? (reg_wdf_done || i_app_wdf_rdy) : !tag_full);
    assign o_app_cmd      = h_we ? CMD_WRITE : CMD_READ;
    assign o_app_addr     = APP_ADDR_WIDTH'({h_addr[MEM_AW-1:3], 3'b000});
    assign req_pop        = o_app_en && i_app_rdy;

    always_ff @(posedge ui_clk) begin
        if (!ui_nrst) reg_wdf_done <= 1'b0;
        else if (req_pop) reg_wdf_done <= 1'b0;
        else if (o_app_wdf_wren && i_app_wdf_rdy) reg_wdf_done <= 1'b1;
    end

    // Tag FIFO (ui_clk): the lane of every read the MIG has taken, oldest first.
    assign tag_full  = (reg_tag_wp - reg_tag_rp) == (TAG_AW + 1)'(TAG_DEPTH);
    assign tag_empty = reg_tag_wp == reg_tag_rp;
    assign rd_lane   = reg_tag[reg_tag_rp[TAG_AW-1:0]];

    always_ff @(posedge ui_clk) begin
        if (!ui_nrst) begin
            reg_tag_wp <= '0;
            reg_tag_rp <= '0;
        end else begin
            if (req_pop && !h_we) reg_tag_wp <= reg_tag_wp + 1'b1;
            if (i_app_rd_data_valid) reg_tag_rp <= reg_tag_rp + 1'b1;
        end
    end

    always_ff @(posedge ui_clk) begin
        if (req_pop && !h_we) reg_tag[reg_tag_wp[TAG_AW-1:0]] <= h_addr[2:0];
    end

    // Response FIFO, ui_clk -> clk.
    logic rsp_full;
    logic rsp_empty;

    async_fifo #(
        .WIDTH(32),
        .DEPTH(RSP_DEPTH)
    ) u_rsp_fifo (
        .wclk      (ui_clk),
        .wnrst     (ui_nrst),
        .i_wr_en   (i_app_rd_data_valid),
        .i_wr_data (i_app_rd_data[{rd_lane, 5'b00000}+:32]),
        .o_wr_full (rsp_full),
        .rclk      (clk),
        .rnrst     (nrst),
        .i_rd_en   (!rsp_empty),
        .o_rd_data (o_mem_rsp_data),
        .o_rd_empty(rsp_empty)
    );

    assign o_mem_rsp_valid = !rsp_empty;

    always_ff @(posedge ui_clk) begin
        if (!ui_nrst) o_ui_error <= 1'b0;
        else if (i_app_rd_data_valid && (rsp_full || tag_empty)) o_ui_error <= 1'b1;
    end
endmodule
