module add64(input clk, input [63:0] a, b,
             input [15:0] c, d, output reg [63:0] q, output reg [15:0] side);
    reg [63:0] a_q, b_q;
    reg [15:0] c_q, d_q;
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        c_q <= c;
        d_q <= d;
        q <= a_q + b_q;
        side <= c_q + d_q;
    end
endmodule

module mul24(input clk, input signed [23:0] a, b, output reg signed [47:0] q);
    reg signed [23:0] a_q, b_q;
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        q <= a_q * b_q;
    end
endmodule

module mul32(input clk, input [31:0] a, b, output reg [63:0] q);
    reg [31:0] a_q, b_q;
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        q <= a_q * b_q;
    end
endmodule

module mac24(input clk, input signed [23:0] a, b, input signed [47:0] c,
             output reg signed [47:0] q);
    reg signed [23:0] a_q, b_q;
    reg signed [47:0] c_q;
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        c_q <= c;
        q <= a_q * b_q + c_q;
    end
endmodule

module dot8(input clk, input [31:0] a, b, output reg signed [17:0] q);
    reg [31:0] a_q, b_q;
    wire signed [17:0] p0 = $signed(a_q[7:0])   * $signed(b_q[7:0]);
    wire signed [17:0] p1 = $signed(a_q[15:8])  * $signed(b_q[15:8]);
    wire signed [17:0] p2 = $signed(a_q[23:16]) * $signed(b_q[23:16]);
    wire signed [17:0] p3 = $signed(a_q[31:24]) * $signed(b_q[31:24]);
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        q <= p0 + p1 + p2 + p3;
    end
endmodule

module sum4(input clk, input [23:0] a, b, c, d, output reg [25:0] q);
    reg [23:0] a_q, b_q, c_q, d_q;
    always @(posedge clk) begin
        a_q <= a;
        b_q <= b;
        c_q <= c;
        d_q <= d;
        q <= a_q + b_q + c_q + d_q;
    end
endmodule
