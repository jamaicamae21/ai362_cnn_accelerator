`timescale 1ns / 1ps

module PE #(
    parameter int DATA_WIDTH = 8,
    parameter int ACCU_WIDTH = 32
) (
    input logic clk,
    input logic nrst,

    input logic pipeline_en,
    input logic pipeline_clr,
    input logic accu_clr,
    input logic shift_load,
    input logic shift_en,

    input logic signed [DATA_WIDTH-1:0] i_feat,
    input logic signed [DATA_WIDTH-1:0] i_filt,
    input logic signed [ACCU_WIDTH-1:0] i_psum,

    output logic signed [DATA_WIDTH-1:0] o_feat,
    output logic signed [DATA_WIDTH-1:0] o_filt,
    output logic signed [ACCU_WIDTH-1:0] o_psum
);

    // Part B: the PE. Fill in the four always_ff bodies and prod_ext. Every register and wire is
    // already declared for you, and every one is `signed` so that negative numbers work. When you
    // multiply, cast both inputs with $signed(). When you widen the product into prod_ext, copy
    // its top bit into the new bits (sign extension), do not fill them with zeros.
    //
    // Reset is synchronous: on a rising clock edge while nrst is 0, every register becomes 0.

    logic signed [DATA_WIDTH-1:0] reg_feat;
    logic signed [DATA_WIDTH-1:0] reg_filt;

    // Stage 1: input registers. pipeline_clr sets both to 0, else if pipeline_en is 1 they take
    // i_feat and i_filt, else they keep their value.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_feat <= '0;
            reg_filt <= '0;
        end else if (pipeline_clr) begin
            reg_feat <= '0;
            reg_filt <= '0;
        end else if (pipeline_en) begin
            reg_feat <= i_feat;
            reg_filt <= i_filt;
        end
    end

    assign o_feat = reg_feat;
    assign o_filt = reg_filt;

    logic signed [2*DATA_WIDTH-1:0] reg_prod;
    logic signed [  ACCU_WIDTH-1:0] prod_ext;
    logic signed [  ACCU_WIDTH-1:0] reg_accu;

    // Stage 2: product register. Same control as stage 1: pipeline_clr sets it to 0, else if
    // pipeline_en is 1 it takes reg_feat * reg_filt.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_prod <= '0;
        end else if (pipeline_clr) begin
            reg_prod <= '0;
        end else if (pipeline_en) begin
            reg_prod <= $signed(reg_feat) * $signed(reg_filt);
        end
    end

    assign prod_ext = {{(ACCU_WIDTH - 2*DATA_WIDTH){reg_prod[2*DATA_WIDTH-1]}}, reg_prod}; 

    // Stage 3: accumulator. accu_clr sets it to 0 (and wins over pipeline_en), else if
    // pipeline_en is 1 it adds prod_ext to itself.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_accu <= '0;
        end else if (accu_clr) begin
            reg_accu <= '0;
        end else if (pipeline_en) begin
            reg_accu <= reg_accu + prod_ext;
        end
    end

    logic signed [ACCU_WIDTH-1:0] reg_shift;

    // Output shift register. Not controlled by pipeline_en. shift_load copies reg_accu into it
    // (and wins over shift_en), else if shift_en is 1 it takes i_psum from the PE on its left.
    always_ff @(posedge clk) begin
        if (!nrst) begin
            reg_shift <= '0;
        end else if (shift_load) begin
            reg_shift <= reg_accu;
        end else if (shift_en) begin
            reg_shift <= i_psum;
        end
    end

    assign o_psum = reg_shift;
endmodule
