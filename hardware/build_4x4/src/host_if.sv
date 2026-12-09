`timescale 1ns / 1ps

// Host interface for accel_top: a stream of 32-bit command words in, a stream of output words out,
// and a port to an on-board memory that holds weights and staged outputs between layers.
//
// Every command starts with a header word {op[3:0], arg[27:0]}, some followed by more words:
//
//   op  name      arg                       then                  effect
//   0   NOP       0 (the whole word is 0)   -                     nothing; the host pads a
//                                                                 transfer with these
//   1   WR_REG    field index i, 0..14      1 word                layer_cfg_t field i
//                                                                 (n = 0 .. out_mode = 14)
//   2   LOAD      {region[3:0], n[23:0]}    n words               scratchpad entries 0, 1, ..,
//                                                                 one per word
//   3   START     ignored                   -                     runs the layer; the next word
//                                                                 is taken after it is done
//   4   READ_OUT  n                         -                     output entries 0..n-1, one per
//                                                                 output word
//   5   WR_M      n                         addr, n words         memory words addr, addr+1, ..
//   6   READ_M    n                         addr                  memory words addr..addr+n-1,
//                                                                 one per output word
//   7   LOAD_M    {region[3:0], n[23:0]}    addr                  LOAD, with its n payload words
//                                                                 read from memory at addr..
//   8   STORE_M   n                         addr, L, S            output entries 0..n-1 to
//                                                                 memory, in rows of L words:
//                                                                 row r starts at addr + r * S
//   9   STAMP     0                         addr                  busy-cycle counter at addr,
//                                                                 active-cycle counter at addr+1
//
// LOAD regions: 1 FEAT and 2 FILT (DATA_WIDTH-bit entries), 3 BIAS (one ACCU_WIDTH-bit bias per
// output channel), 4 QUANT (two words per output channel: m0, then sh, which writes {sh, m0}
// into the channel; n counts words, so it is 2 * K). A value narrower than 32 bits sits in the
// low bits of its word. Entry numbers past a scratchpad's depth wrap, and memory addresses wrap
// at 2**MEM_AW. STORE_M with L = 0 never ends a row, so it stores n contiguous words.
//
// Any other header (an op above 9, a nonzero word with op 0, WR_REG i > 14, a LOAD or LOAD_M
// region other than 1..4) sets o_halted, and host_if then stops taking input until reset: a
// stream that has lost its place among headers and payloads would otherwise turn data into
// commands.
//
// The streams are valid/ready: a word moves in a cycle where both are high. Input is not taken
// during START (until the layer is done), READ_OUT, READ_M, LOAD_M and STORE_M (until their last
// word has moved), so memory traffic and scratchpad loads never overlap a running layer. READ_OUT
// and STORE_M take two cycles per word: one to address the output scratchpad, one to use its
// data.
//
// Memory port: a request (valid/ready; we = 1 writes wdata) and a read response (valid only, no
// backpressure) that returns read data in request order after any number of cycles. host_if
// keeps at most MEM_INFLIGHT reads outstanding (a read counts from the cycle its request is taken
// to the cycle its response arrives), and READ_M issues a read only when its response FIFO
// (MEM_INFLIGHT deep) has room for it, so a response always has somewhere to go. MEM_INFLIGHT
// (at least 2) bounds memory read throughput to MEM_INFLIGHT words per read latency: 4 is enough
// for a BRAM a cycle or two away, a DDR3 behind mem_mig needs 16. The memory must accept
// MEM_INFLIGHT outstanding reads (mem_mig: MAX_READS >= MEM_INFLIGHT).
//
// o_busy is accel_top's busy. o_done is set when a layer finishes and cleared by the next START.
// o_active is high while a command is in progress (any state but waiting for a header, or
// halted).
module host_if #(
    parameter int ROWS          = 4,
    parameter int COLS          = 4,
    parameter int DATA_WIDTH    = 8,
    parameter int ACCU_WIDTH    = 32,
    parameter int ADDR_WIDTH    = 10,
    parameter int OUT_PORTS     = ROWS,
    parameter int M0_WIDTH      = 16,
    parameter int CH_ADDR_WIDTH = 8,
    parameter int MEM_AW        = 16,
    parameter int MEM_INFLIGHT  = 16
) (
    input logic clk,
    input logic nrst,

    input  logic        i_in_valid,
    input  logic [31:0] i_in_data,
    output logic        o_in_ready,

    output logic        o_out_valid,
    output logic [31:0] o_out_data,
    input  logic        i_out_ready,

    output logic              o_mem_req_valid,
    output logic              o_mem_req_we,
    output logic [MEM_AW-1:0] o_mem_req_addr,
    output logic [      31:0] o_mem_req_wdata,
    input  logic              i_mem_req_ready,
    input  logic              i_mem_rsp_valid,
    input  logic [      31:0] i_mem_rsp_data,

    output logic        o_busy,
    output logic        o_done,
    output logic        o_halted,
    output logic        o_active,
    output logic [31:0] o_busy_cycles,
    output logic [31:0] o_active_cycles
);
    localparam int FW = accel_pkg::CFG_FIELD_WIDTH;
    localparam int NF = accel_pkg::CFG_FIELDS;
    localparam int CFG_WIDTH = NF * FW;
    localparam int SH_WIDTH = 6;
    localparam int IFW = $clog2(MEM_INFLIGHT + 1);  // counts 0 .. MEM_INFLIGHT
    localparam int SUMW = IFW + 1;  // inflight + FIFO count, up to 2 * MEM_INFLIGHT
    localparam int PW = $clog2(MEM_INFLIGHT);  // READ_M's FIFO pointers

    typedef enum logic [3:0] {
        OP_NOP      = 4'd0,
        OP_WR_REG   = 4'd1,
        OP_LOAD     = 4'd2,
        OP_START    = 4'd3,
        OP_READ_OUT = 4'd4,
        OP_WR_M     = 4'd5,
        OP_READ_M   = 4'd6,
        OP_LOAD_M   = 4'd7,
        OP_STORE_M  = 4'd8,
        OP_STAMP    = 4'd9
    } op_e;

    typedef enum logic [3:0] {
        R_FEAT  = 4'd1,
        R_FILT  = 4'd2,
        R_BIAS  = 4'd3,
        R_QUANT = 4'd4
    } region_e;

    typedef enum logic [4:0] {
        S_HDR,           // waiting for a header
        S_REG,           // waiting for WR_REG's value
        S_LOAD,          // taking LOAD's payload
        S_RUN,           // layer running
        S_READ_ADDR,     // output entry addressed; its data arrives next cycle
        S_READ_DATA,     // output entry on o_out_data, waiting for i_out_ready
        S_MADDR,         // waiting for a memory op's address word
        S_RUNLEN,        // waiting for STORE_M's L
        S_STRIDE,        // waiting for STORE_M's S
        S_WRM,           // WR_M payload words to memory
        S_RDM,           // READ_M: memory reads out to the out stream
        S_LDM,           // LOAD_M: memory reads into a scratchpad
        S_STM_ADDR,      // STORE_M: output entry addressed; its data arrives next cycle
        S_STM_DATA,      // STORE_M: output entry on o_mem_req_wdata, waiting for i_mem_req_ready
        S_STAMP_BUSY,    // STAMP: busy counter write
        S_STAMP_ACTIVE,  // STAMP: active counter write
        S_HALT
    } state_e;

    state_e reg_state;
    op_e reg_op;  // the memory op waiting for its address word
    logic [FW-1:0] reg_idx;
    region_e reg_region;
    logic [23:0] reg_count;  // payload words or output entries still to move
    logic [23:0] reg_entry;  // entry number of the next one
    logic [CFG_WIDTH-1:0] reg_cfg;
    logic [M0_WIDTH-1:0] reg_m0;
    logic reg_done;

    // Memory side: next address, STORE_M's row start, L, S and position in the row.
    logic [MEM_AW-1:0] reg_maddr;
    logic [MEM_AW-1:0] reg_row;
    logic [23:0] reg_runlen;
    logic [MEM_AW-1:0] reg_stride;
    logic [23:0] reg_inrow;
    logic [23:0] reg_reads;  // read requests still to issue
    logic [IFW-1:0] reg_inflight;

    // READ_M's response FIFO.
    logic [31:0] reg_fifo[MEM_INFLIGHT];
    logic [PW-1:0] reg_wptr;
    logic [PW-1:0] reg_rptr;
    logic [IFW-1:0] reg_fcnt;

    // The header fields of the input word.
    op_e op;
    logic [27:0] arg;
    region_e arg_region;
    logic [23:0] arg_n;
    assign op         = op_e'(i_in_data[31:28]);
    assign arg        = i_in_data[27:0];
    assign arg_region = region_e'(arg[27:24]);
    assign arg_n      = arg[23:0];

    logic in_fire;
    logic hdr;
    logic bad_hdr;
    logic load_wr;
    logic start;
    assign o_in_ready = reg_state == S_HDR || reg_state == S_REG || reg_state == S_LOAD ||
        reg_state == S_MADDR || reg_state == S_RUNLEN || reg_state == S_STRIDE ||
        (reg_state == S_WRM && i_mem_req_ready);
    assign in_fire = i_in_valid && o_in_ready;
    assign hdr = in_fire && reg_state == S_HDR;
    assign start = hdr && op == OP_START;

    always_comb begin
        unique case (op)
            OP_NOP:                bad_hdr = arg != '0;
            OP_WR_REG:             bad_hdr = arg >= 28'(NF);
            OP_LOAD, OP_LOAD_M:    bad_hdr = arg_region < R_FEAT || arg_region > R_QUANT;
            OP_START, OP_READ_OUT: bad_hdr = 1'b0;
            OP_WR_M, OP_READ_M:    bad_hdr = 1'b0;
            OP_STORE_M:            bad_hdr = 1'b0;
            OP_STAMP:              bad_hdr = arg != '0;
            default:               bad_hdr = 1'b1;
        endcase
    end

    // Memory reads: READ_M and LOAD_M issue while requests remain and a response has room.
    // LOAD_M writes every response straight into a scratchpad; READ_M's must fit in the FIFO.
    logic rd_room;
    logic rd_req;
    logic wr_req;
    logic req_fire;
    logic rd_fire;
    logic rsp_rdm;
    logic rsp_ldm;
    logic fifo_pop;
    assign rd_room = reg_state == S_RDM ?
        SUMW'(reg_inflight) + SUMW'(reg_fcnt) < SUMW'(MEM_INFLIGHT) :
        reg_inflight < IFW'(MEM_INFLIGHT);
    assign rd_req = (reg_state == S_RDM || reg_state == S_LDM) && reg_reads != '0 && rd_room;
    assign wr_req = (reg_state == S_WRM && i_in_valid) || reg_state == S_STM_DATA ||
        reg_state == S_STAMP_BUSY || reg_state == S_STAMP_ACTIVE;
    assign o_mem_req_valid = rd_req || wr_req;
    assign o_mem_req_we = wr_req;
    assign o_mem_req_addr = reg_maddr;
    assign req_fire = o_mem_req_valid && i_mem_req_ready;
    assign rd_fire = rd_req && i_mem_req_ready;
    assign rsp_rdm = i_mem_rsp_valid && reg_state == S_RDM;
    assign rsp_ldm = i_mem_rsp_valid && reg_state == S_LDM;
    assign fifo_pop = reg_state == S_RDM && reg_fcnt != '0 && i_out_ready;

    // LOAD's payload comes from the in stream, LOAD_M's from memory responses.
    logic [31:0] ld_data;
    assign load_wr = (in_fire && reg_state == S_LOAD) || rsp_ldm;
    assign ld_data = reg_state == S_LDM ? i_mem_rsp_data : i_in_data;

    // QUANT takes two words per channel, so its channel is reg_entry / 2.
    logic [CH_ADDR_WIDTH-1:0] ch_waddr;
    assign ch_waddr = reg_region == R_QUANT ? reg_entry[CH_ADDR_WIDTH:1] :
        reg_entry[CH_ADDR_WIDTH-1:0];

    logic                  accel_done;
    logic [ACCU_WIDTH-1:0] out_rdata;

    accel_top #(
        .ROWS         (ROWS),
        .COLS         (COLS),
        .DATA_WIDTH   (DATA_WIDTH),
        .ACCU_WIDTH   (ACCU_WIDTH),
        .ADDR_WIDTH   (ADDR_WIDTH),
        .OUT_PORTS    (OUT_PORTS),
        .M0_WIDTH     (M0_WIDTH),
        .CH_ADDR_WIDTH(CH_ADDR_WIDTH)
    ) u_accel (
        .clk          (clk),
        .nrst         (nrst),
        .i_cfg        (accel_pkg::layer_cfg_t'(reg_cfg)),
        .i_start      (start),
        .o_busy       (o_busy),
        .o_done       (accel_done),
        .i_feat_wen   (load_wr && reg_region == R_FEAT),
        .i_feat_waddr (reg_entry[ADDR_WIDTH-1:0]),
        .i_feat_wdata (ld_data[DATA_WIDTH-1:0]),
        .i_filt_wen   (load_wr && reg_region == R_FILT),
        .i_filt_waddr (reg_entry[ADDR_WIDTH-1:0]),
        .i_filt_wdata (ld_data[DATA_WIDTH-1:0]),
        .i_bias_wen   (load_wr && reg_region == R_BIAS),
        .i_bias_wdata (ld_data[ACCU_WIDTH-1:0]),
        .i_quant_wen  (load_wr && reg_region == R_QUANT && reg_entry[0]),
        .i_quant_wdata({ld_data[SH_WIDTH-1:0], reg_m0}),
        .i_ch_waddr   (ch_waddr),
        .i_out_raddr  (reg_entry[ADDR_WIDTH-1:0]),
        .o_out_rdata  (out_rdata)
    );

    // WR_M passes its payload words through; STORE_M writes the addressed output entry, which
    // holds in S_STM_DATA because the output scratchpad stays addressed at reg_entry.
    assign o_mem_req_wdata = reg_state == S_WRM ? i_in_data :
        reg_state == S_STAMP_BUSY ? o_busy_cycles :
        reg_state == S_STAMP_ACTIVE ? o_active_cycles : 32'(out_rdata);

    // In S_READ_DATA the output scratchpad is still addressed at reg_entry, so its data holds
    // while the out stream stalls.
    assign o_out_valid = reg_state == S_READ_DATA || (reg_state == S_RDM && reg_fcnt != '0);
    assign o_out_data = reg_state == S_RDM ? reg_fifo[reg_rptr] : 32'(out_rdata);
    assign o_done = reg_done;
    assign o_halted = reg_state == S_HALT;
    assign o_active = reg_state != S_HDR && reg_state != S_HALT;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            o_busy_cycles   <= '0;
            o_active_cycles <= '0;
        end else begin
            if (o_busy) o_busy_cycles <= o_busy_cycles + 1'b1;
            if (o_active) o_active_cycles <= o_active_cycles + 1'b1;
        end
    end

    // STORE_M's next address: the next word of the row, or the start of the next row.
    logic row_end;
    assign row_end = reg_inrow == reg_runlen - 1'b1;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_inflight <= '0;
            reg_wptr     <= '0;
            reg_rptr     <= '0;
            reg_fcnt     <= '0;
        end else begin
            reg_inflight <= reg_inflight + IFW'(rd_fire) - IFW'(i_mem_rsp_valid);
            if (rsp_rdm) begin
                reg_fifo[reg_wptr] <= i_mem_rsp_data;
                reg_wptr           <= reg_wptr == PW'(MEM_INFLIGHT - 1) ? '0 : reg_wptr + 1'b1;
            end
            if (fifo_pop) reg_rptr <= reg_rptr == PW'(MEM_INFLIGHT - 1) ? '0 : reg_rptr + 1'b1;
            reg_fcnt <= reg_fcnt + IFW'(rsp_rdm) - IFW'(fifo_pop);
        end
    end

    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_state  <= S_HDR;
            reg_op     <= OP_NOP;
            reg_idx    <= '0;
            reg_region <= R_FEAT;
            reg_count  <= '0;
            reg_entry  <= '0;
            reg_cfg    <= '0;
            reg_m0     <= '0;
            reg_done   <= 1'b0;
            reg_maddr  <= '0;
            reg_row    <= '0;
            reg_runlen <= '0;
            reg_stride <= '0;
            reg_inrow  <= '0;
            reg_reads  <= '0;
        end else begin
            if (start) begin
                reg_done <= 1'b0;
            end else if (accel_done) begin
                reg_done <= 1'b1;
            end

            if (rd_fire) begin
                reg_maddr <= reg_maddr + 1'b1;
                reg_reads <= reg_reads - 1'b1;
            end

            if (load_wr) begin
                if (reg_region == R_QUANT && !reg_entry[0]) reg_m0 <= ld_data[M0_WIDTH-1:0];
                reg_entry <= reg_entry + 1'b1;
                reg_count <= reg_count - 1'b1;
                if (reg_count == 24'd1) reg_state <= S_HDR;
            end

            unique case (reg_state)
                S_HDR: begin
                    if (hdr) begin
                        reg_entry <= '0;
                        reg_op    <= op;
                        reg_count <= arg_n;
                        reg_reads <= arg_n;
                        if (bad_hdr) begin
                            reg_state <= S_HALT;
                        end else begin
                            unique case (op)
                                OP_WR_REG: begin
                                    reg_idx   <= arg[FW-1:0];
                                    reg_state <= S_REG;
                                end
                                OP_LOAD: begin
                                    reg_region <= arg_region;
                                    if (arg_n != '0) reg_state <= S_LOAD;
                                end
                                OP_START:                                 reg_state <= S_RUN;
                                OP_READ_OUT: begin
                                    if (arg_n != '0) reg_state <= S_READ_ADDR;
                                end
                                OP_LOAD_M: begin
                                    reg_region <= arg_region;
                                    reg_state  <= S_MADDR;
                                end
                                OP_WR_M, OP_READ_M, OP_STORE_M, OP_STAMP: reg_state <= S_MADDR;
                                default:                                  ;
                            endcase
                        end
                    end
                end
                S_REG: begin
                    if (in_fire) begin
                        for (int i = 0; i < NF; i++) begin
                            if (reg_idx == FW'(i)) reg_cfg[(NF-1-i)*FW+:FW] <= i_in_data[FW-1:0];
                        end
                        reg_state <= S_HDR;
                    end
                end
                S_MADDR: begin
                    if (in_fire) begin
                        reg_maddr <= i_in_data[MEM_AW-1:0];
                        reg_row   <= i_in_data[MEM_AW-1:0];
                        if (reg_op == OP_STORE_M) reg_state <= S_RUNLEN;
                        else if (reg_op == OP_STAMP) reg_state <= S_STAMP_BUSY;
                        else if (reg_count == '0) reg_state <= S_HDR;
                        else if (reg_op == OP_WR_M) reg_state <= S_WRM;
                        else if (reg_op == OP_READ_M) reg_state <= S_RDM;
                        else reg_state <= S_LDM;
                    end
                end
                S_RUNLEN: begin
                    if (in_fire) begin
                        reg_runlen <= i_in_data[23:0];
                        reg_state  <= S_STRIDE;
                    end
                end
                S_STRIDE: begin
                    if (in_fire) begin
                        reg_stride <= i_in_data[MEM_AW-1:0];
                        reg_inrow  <= '0;
                        if (reg_count == '0) reg_state <= S_HDR;
                        else reg_state <= S_STM_ADDR;
                    end
                end
                S_WRM: begin
                    if (in_fire) begin
                        reg_maddr <= reg_maddr + 1'b1;
                        reg_count <= reg_count - 1'b1;
                        if (reg_count == 24'd1) reg_state <= S_HDR;
                    end
                end
                S_RDM: begin
                    if (fifo_pop) begin
                        reg_count <= reg_count - 1'b1;
                        if (reg_count == 24'd1) reg_state <= S_HDR;
                    end
                end
                S_STM_ADDR:            reg_state <= S_STM_DATA;
                S_STM_DATA: begin
                    if (req_fire) begin
                        if (row_end) begin
                            reg_inrow <= '0;
                            reg_row   <= reg_row + reg_stride;
                            reg_maddr <= reg_row + reg_stride;
                        end else begin
                            reg_inrow <= reg_inrow + 1'b1;
                            reg_maddr <= reg_maddr + 1'b1;
                        end
                        reg_entry <= reg_entry + 1'b1;
                        reg_count <= reg_count - 1'b1;
                        if (reg_count == 24'd1) reg_state <= S_HDR;
                        else reg_state <= S_STM_ADDR;
                    end
                end
                S_STAMP_BUSY: begin
                    if (req_fire) begin
                        reg_maddr <= reg_maddr + 1'b1;
                        reg_state <= S_STAMP_ACTIVE;
                    end
                end
                S_STAMP_ACTIVE: begin
                    if (req_fire) reg_state <= S_HDR;
                end
                S_RUN: begin
                    if (accel_done) reg_state <= S_HDR;
                end
                S_READ_ADDR:           reg_state <= S_READ_DATA;
                S_READ_DATA: begin
                    if (i_out_ready) begin
                        reg_entry <= reg_entry + 1'b1;
                        reg_count <= reg_count - 1'b1;
                        if (reg_count == 24'd1) reg_state <= S_HDR;
                        else reg_state <= S_READ_ADDR;
                    end
                end
                S_LOAD, S_LDM, S_HALT: ;
                default:               reg_state <= S_HALT;
            endcase
        end
    end

    // Elaboration guard, simulation only: every value must fit in one 32-bit word.
    // synopsys translate_off
    initial begin
        if (DATA_WIDTH > 32 || ACCU_WIDTH > 32 || M0_WIDTH > 32 || FW > 32 || MEM_AW > 32) begin
            $fatal(1, "host_if: a value is wider than the 32-bit stream word");
        end
        if (MEM_INFLIGHT < 2) $fatal(1, "host_if: MEM_INFLIGHT must be at least 2");
    end
    // synopsys translate_on
endmodule
