module mapping_demo (
    input clk, rst, en,
    input [3:0] a, b, c,
    output reg [7:0] q_en,
    output reg [3:0] q_sync, q_neg
);
    always @(posedge clk) begin
        if (en) q_en <= a * b + c;
        q_sync <= rst ? 4'b0 : a;
    end

    always @(negedge clk)
        q_neg <= b;
endmodule
