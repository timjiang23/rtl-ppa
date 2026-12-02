module latency_miter(input clk, input [7:0] a, b);
    wire [7:0] original = a + b;
    reg [7:0] revised;
    reg [7:0] aligned;
    reg valid = 0;
    always @(posedge clk) begin
        revised <= a + (~b) + b + b + 8'd1;
        aligned <= original;
        valid <= 1;
    end
    always @* if (valid) assert (aligned == revised);
endmodule
