`timescale 1ns / 1ps

module spad_mp #(
    parameter int WRITE_PORTS = 1,
    parameter int READ_PORTS  = 4,
    parameter int DATA_WIDTH  = 8,
    parameter int ADDR_WIDTH  = 10,

    localparam int DEPTH = 1 << ADDR_WIDTH
) (
    input logic clk,

    input  logic [READ_PORTS-1:0][ADDR_WIDTH-1:0] r_addr,
    output logic [READ_PORTS-1:0][DATA_WIDTH-1:0] r_data,

    input logic [WRITE_PORTS-1:0]                 wen,
    input logic [WRITE_PORTS-1:0][ADDR_WIDTH-1:0] w_addr,
    input logic [WRITE_PORTS-1:0][DATA_WIDTH-1:0] w_data
);
    // Storage array: 2**ADDR_WIDTH entries, each DATA_WIDTH bits wide
    logic [DATA_WIDTH-1:0] mem[DEPTH];

    // Synchronous read ports
    always_ff @(posedge clk) begin : read
        for (int r = 0; r < READ_PORTS; r++) begin : gen_read
            r_data[r] <= mem[r_addr[r]];
        end
    end

    // Synchronous write ports (priority: higher index wins on address conflict)
    always_ff @(posedge clk) begin
        for (int w = 0; w < WRITE_PORTS; w++) begin
            if (wen[w]) begin
                mem[w_addr[w]] <= w_data[w];
            end
        end
    end
endmodule
