`timescale 1ns / 1ps

// Dual-clock FIFO: written on wclk, read on rclk, with no relation between the two clocks.
//
// The read side is first-word-fall-through: while o_rd_empty is low, o_rd_data is the oldest word,
// and i_rd_en pops it. i_wr_en pushes i_wr_data unless o_wr_full is high (a write while full is
// dropped). Each side has its own active-low synchronous reset (wnrst on wclk, rnrst on rclk); the
// two must be held low together, long enough for both clocks to see it, since a FIFO reset on
// one side only leaves the pointers disagreeing.
//
// Clock-domain crossing. Each side keeps a binary pointer (addresses the storage) and a Gray-code
// copy of it, both flops of its own clock, one bit wider than the address so full and empty can be
// told apart. Only the Gray pointers cross, each through two flops of the other clock, with no
// logic between the launching flop and the first synchronizer flop. A Gray pointer changes one
// bit per step, so a synchronizer that samples it mid-change resolves to either the old or the
// new value, both of which are real past values of the pointer: never a pointer that was never
// there. A synchronized pointer is therefore only ever late, and lateness is safe in both
// directions: the writer sees the reader's pointer late, so it thinks the FIFO is fuller than it
// is (o_wr_full may stay high a few wclk cycles after a pop); the reader sees the writer's pointer
// late, so a pushed word appears a few rclk cycles later. The storage is written on wclk and read
// without a clock on the read side; a word is only read after its write pointer step has crossed
// the synchronizer, at least two rclk edges after the write, so the read never sees a word mid-
// write. DEPTH must be a power of 2 (Gray wrap-around), at least 2.
module async_fifo #(
    parameter int WIDTH = 32,
    parameter int DEPTH = 8
) (
    input  logic             wclk,
    input  logic             wnrst,
    input  logic             i_wr_en,
    input  logic [WIDTH-1:0] i_wr_data,
    output logic             o_wr_full,

    input  logic             rclk,
    input  logic             rnrst,
    input  logic             i_rd_en,
    output logic [WIDTH-1:0] o_rd_data,
    output logic             o_rd_empty
);
    localparam int AW = $clog2(DEPTH);

    logic [WIDTH-1:0] mem                                                   [DEPTH];
    logic [     AW:0] reg_wbin;
    logic [     AW:0] reg_wgray;
    logic [     AW:0] reg_rbin;
    logic [     AW:0] reg_rgray;
    // ASYNC_REG: Vivado places each synchronizer pair together and treats it as one (no SRL, no
    // retiming); other tools ignore the attribute.
    (* ASYNC_REG = "TRUE" *)logic [     AW:0] reg_rgray_w1;  // reg_rgray synchronized into wclk
    (* ASYNC_REG = "TRUE" *)logic [     AW:0] reg_rgray_w2;
    (* ASYNC_REG = "TRUE" *)logic [     AW:0] reg_wgray_r1;  // reg_wgray synchronized into rclk
    (* ASYNC_REG = "TRUE" *)logic [     AW:0] reg_wgray_r2;
    logic [     AW:0] wbin_next;
    logic [     AW:0] rbin_next;
    logic [     AW:0] rbin_w;  // the read pointer as the write side sees it
    logic [     AW:0] wbin_r;  // the write pointer as the read side sees it
    logic             wr_fire;
    logic             rd_fire;

    // Write side (wclk).
    assign wr_fire   = i_wr_en && !o_wr_full;
    assign wbin_next = reg_wbin + 1'b1;
    always_comb for (int i = 0; i <= AW; i++) rbin_w[i] = ^(reg_rgray_w2 >> i);  // Gray to binary
    assign o_wr_full = (reg_wbin - rbin_w) == (AW + 1)'(DEPTH);

    always_ff @(posedge wclk) begin
        if (!wnrst) begin
            reg_wbin     <= '0;
            reg_wgray    <= '0;
            reg_rgray_w1 <= '0;
            reg_rgray_w2 <= '0;
        end else begin
            reg_rgray_w1 <= reg_rgray;
            reg_rgray_w2 <= reg_rgray_w1;
            if (wr_fire) begin
                reg_wbin  <= wbin_next;
                reg_wgray <= wbin_next ^ (wbin_next >> 1);
            end
        end
    end

    always_ff @(posedge wclk) begin
        if (wr_fire) mem[reg_wbin[AW-1:0]] <= i_wr_data;
    end

    // Read side (rclk).
    assign rd_fire   = i_rd_en && !o_rd_empty;
    assign rbin_next = reg_rbin + 1'b1;
    always_comb for (int i = 0; i <= AW; i++) wbin_r[i] = ^(reg_wgray_r2 >> i);  // Gray to binary
    assign o_rd_empty = reg_rbin == wbin_r;
    assign o_rd_data  = mem[reg_rbin[AW-1:0]];

    always_ff @(posedge rclk) begin
        if (!rnrst) begin
            reg_rbin     <= '0;
            reg_rgray    <= '0;
            reg_wgray_r1 <= '0;
            reg_wgray_r2 <= '0;
        end else begin
            reg_wgray_r1 <= reg_wgray;
            reg_wgray_r2 <= reg_wgray_r1;
            if (rd_fire) begin
                reg_rbin  <= rbin_next;
                reg_rgray <= rbin_next ^ (rbin_next >> 1);
            end
        end
    end
endmodule
