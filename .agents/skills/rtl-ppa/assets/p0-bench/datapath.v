module datapath(input [63:0] a,b,c, input sel,
                output [7:0] add8, output [15:0] add16, output [31:0] add32,
                output [63:0] add64, output [16:0] sub17,
                output [11:0] us, output signed [11:0] ss,
                output [8:0] trunc9, output [12:0] dot,
                output [15:0] mac, fma, output [7:0] control, output tiny);
    assign add8 = a[7:0] + b[7:0];
    assign add16 = a[15:0] + b[15:0];
    assign add32 = a[31:0] + b[31:0];
    assign add64 = a + b;
    assign sub17 = a[16:0] - c[16:0];
    assign us = a[5:0] * b[5:0];
    assign ss = $signed(a[11:6]) * $signed(b[11:6]);
    assign trunc9 = a[20:14] * c[4:0];
    assign dot = a[3:0] * b[3:0] + a[7:4] * c[7:4] + b[11:8] * c[11:8];
    assign mac = a[7:0] * b[7:0] + c[15:0];
    assign fma = a[7:0] * c[7:0] + b[15:0] + c[31:16];
    assign control = sel ? (a[7:0] ^ c[7:0]) : (b[7:0] & c[7:0]);
    assign tiny = a[0] + c[0];
endmodule

module multiplier(input signed [4:0] a, input signed [6:0] b,
                  output signed [10:0] q);
    assign q = a * b;
endmodule

module register_array(input clk, we, input [2:0] addr, input [7:0] d,
                      output [7:0] q);
    reg [7:0] mem [0:7];
    always @(posedge clk)
        if (we) mem[addr] <= d;
    assign q = mem[addr];
endmodule

module prefix_odd(input [16:0] a, b, output [16:0] q);
    assign q = a - b;
endmodule

module register_reset(input clk, rst, en, input [3:0] d, output reg [3:0] q);
    always @(posedge clk)
        if (rst) q <= 0;
        else if (en) q <= d;
endmodule

module unsigned_multiplier(input [4:0] a, input [6:0] b, output [8:0] q);
    assign q = a * b;
endmodule
