`timescale 1ns/1ps
module demo(
    input wire clk,
    input wire a,
    input wire b,
    output reg q
);
    always @(posedge clk) begin
        q <= a ^ b;
    end
endmodule
