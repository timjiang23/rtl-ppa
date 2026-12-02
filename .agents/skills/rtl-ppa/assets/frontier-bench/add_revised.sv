module add64(input clk, input [63:0] a, b,
             input [15:0] c, d, output reg [63:0] q, output reg [15:0] side);
    reg [63:0] a_q, b_q;
    reg [15:0] c_q, d_q;
    wire [32:0] lo = {1'b0, a_q[31:0]} + {1'b0, b_q[31:0]};
    wire [31:0] hi = a_q[63:32] + b_q[63:32];
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        c_q <= c;
        d_q <= d;
        q <= {hi + {31'b0, lo[32]}, lo[31:0]};
        side <= c_q + d_q;
    end
endmodule
