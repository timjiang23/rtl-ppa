module miter(input clk, input [63:0] a,b, input [15:0] c,d);
  wire [63:0] original, revised;
  wire [15:0] original_side, revised_side;
  reg [1:0] filled = 0;
  always @(posedge clk) filled <= {filled[0],1'b1};
  add64 gold(clk,a,b,c,d,original,original_side);
  revised_add64 gate_rtl(clk,a,b,c,d,revised,revised_side);
  always @* if (filled[1]) assert({original,original_side} == {revised,revised_side});
endmodule
