`timescale 1ns / 1ps

// Output stage: bias add, requantization and ReLU between the output router and the output
// scratchpad, OUT_PORTS identical lanes.
//
// Lane j takes the router's write port j (i_wen, i_waddr, i_wdata = acc) and the drain column's
// channel values, the same for every lane: the bias, and the multiplier m0 with its shift sh.
// It computes
//     s = acc + bias                          ACCU_WIDTH bits, wrapping
//     p = s * m0                              m0 unsigned, PW = ACCU_WIDTH + M0_WIDTH bits
//     y = ((p >>> (sh-1)) + 1) >>> 1          = (p + 2^(sh-1)) >>> sh, round half up, sh >= 1
// and writes, per the layer's i_out_mode:
//     RAW32        s
//     REQUANT      y clamped to [-128, 127], sign-extended to ACCU_WIDTH bits
//     REQUANT_RELU y clamped to [0, 127]
//
// Fixed latency of two cycles in every mode. The channel buffers are read on the drain cycle and
// answer one cycle later, so register R0 holds the router's outputs for one cycle to meet that
// read data (i_bias, i_m0, i_sh arrive in the R0 cycle). Stage 1, between R0 and R1: bias add and
// multiply. Stage 2, between R1 and the output-scratchpad write: round, shift, clamp and the mode
// select. Write enable and address travel with the data.
module output_stage #(
    parameter int OUT_PORTS  = 4,
    parameter int ACCU_WIDTH = 32,
    parameter int ADDR_WIDTH = 10,
    parameter int M0_WIDTH   = 16,

    localparam int SH_WIDTH = 6
) (
    input logic clk,
    input logic nrst,

    input accel_pkg::out_mode_e i_out_mode,

    input logic [OUT_PORTS-1:0]                 i_wen,
    input logic [OUT_PORTS-1:0][ADDR_WIDTH-1:0] i_waddr,
    input logic [OUT_PORTS-1:0][ACCU_WIDTH-1:0] i_wdata,

    input logic [ACCU_WIDTH-1:0] i_bias,
    input logic [  M0_WIDTH-1:0] i_m0,
    input logic [  SH_WIDTH-1:0] i_sh,

    output logic [OUT_PORTS-1:0]                 o_wen,
    output logic [OUT_PORTS-1:0][ADDR_WIDTH-1:0] o_waddr,
    output logic [OUT_PORTS-1:0][ACCU_WIDTH-1:0] o_wdata
);
    // Part B: output_stage. Fill in R0 and R1 (the two always_ff), stage 1 (sum, prod) and
    // stage 2 (sh_m1, lo, half, y, clamped, o_wdata) in the always_comb blocks, and o_wen and
    // o_waddr. The module comment above gives every formula and the latency.
    localparam int PW = ACCU_WIDTH + M0_WIDTH;

    // R0: the router's outputs, one cycle late, in phase with the channel-buffer read data.
    logic [OUT_PORTS-1:0]                 reg_wen0;
    logic [OUT_PORTS-1:0][ADDR_WIDTH-1:0] reg_waddr0;
    logic [OUT_PORTS-1:0][ACCU_WIDTH-1:0] reg_acc0;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_wen0   <= '0;
            reg_waddr0 <= '0;
            reg_acc0   <= '0;
        end else begin
            reg_wen0   <= i_wen;
            reg_waddr0 <= i_waddr;
            reg_acc0   <= i_wdata;
        end
    end

    // Stage 1: bias add, wrapping, and the signed x unsigned multiply.
    logic signed [ACCU_WIDTH-1:0] sum [OUT_PORTS];
    logic signed [        PW-1:0] prod[OUT_PORTS];

    always_comb begin
        for (int j = 0; j < OUT_PORTS; j++) begin
            sum[j] = $signed(reg_acc0[j]) + $signed(i_bias);

            prod[j] = $signed(sum[j]) *
                      $signed({1'b0, i_m0});
        end
    end

    // R1.
    logic [ OUT_PORTS-1:0]                 reg_wen1;
    logic [ OUT_PORTS-1:0][ADDR_WIDTH-1:0] reg_waddr1;
    logic [ACCU_WIDTH-1:0]                 reg_sum1   [OUT_PORTS];
    logic [        PW-1:0]                 reg_prod1  [OUT_PORTS];
    logic [  SH_WIDTH-1:0]                 reg_sh1;

    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_wen1   <= '0;
            reg_waddr1 <= '0;
            reg_sh1    <= '0;

            for (int j = 0; j < OUT_PORTS; j++) begin
                reg_sum1[j]  <= '0;
                reg_prod1[j] <= '0;
            end
        end else begin
            reg_wen1   <= reg_wen0;
            reg_waddr1 <= reg_waddr0;
            reg_sh1    <= i_sh;

            for (int j = 0; j < OUT_PORTS; j++) begin
                reg_sum1[j]  <= sum[j];
                reg_prod1[j] <= prod[j];
            end
        end
    end

    // Stage 2: shift-then-add rounding, clamp, mode select. The rounding adds 1 after a shift of
    // sh-1, so it needs no decoder for 2^(sh-1); sh = 0 is invalid.
    logic        [SH_WIDTH-1:0] sh_m1;
    logic signed [      PW-1:0] lo;
    logic signed [      PW-1:0] half   [OUT_PORTS];
    logic signed [      PW-1:0] y      [OUT_PORTS];
    logic signed [      PW-1:0] clamped[OUT_PORTS];

    assign sh_m1 = reg_sh1 - 1'b1;

    assign lo = (i_out_mode == accel_pkg::REQUANT_RELU)
              ? '0
              : -128;

    always_comb begin
        for (int j = 0; j < OUT_PORTS; j++) begin
            half[j] = $signed(reg_prod1[j]) >>> sh_m1;

            y[j] = (half[j] + 1) >>> 1;

            if (y[j] > 127)
                clamped[j] = 127;
            else if (y[j] < lo)
                clamped[j] = lo;
            else
                clamped[j] = y[j];

            case (i_out_mode)
                accel_pkg::RAW32: begin
                    o_wdata[j] = reg_sum1[j];
                end

                accel_pkg::REQUANT,
                accel_pkg::REQUANT_RELU: begin
                    o_wdata[j] = clamped[j];
                end

                default: begin
                    o_wdata[j] = '0;
                end
            endcase
        end
    end

    assign o_wen   = reg_wen1;
    assign o_waddr = reg_waddr1;

    // Range guard, simulation only: a requantizing write with sh = 0 breaks the rounding. The
    // golden model refuses such a layer; this catches a host that skipped the check.
    // synopsys translate_off
    always @(posedge clk) begin
        if (nrst && |reg_wen0 && i_out_mode != accel_pkg::RAW32 && i_sh == '0) begin
            $error("output_stage: requantizing write with sh = 0");
        end
    end
    // synopsys translate_on
endmodule
