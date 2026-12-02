module prefix_odd(input [16:0] a,b, output [16:0] q);
  assign q = a + (~b) + 17'd1;
endmodule
module register_reset(input clk,rst,en,input [3:0] d,output reg [3:0] q);
  always @(posedge clk)
    q <= rst ? 4'h0 : (en ? d : q);
endmodule
