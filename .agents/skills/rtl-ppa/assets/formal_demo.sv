module demo_formal(input wire clk, input wire a, input wire b);
    wire gold_q;
    wire gate_q;
    reg expected_q;
    reg valid = 1'b0;

    demo gold (.clk(clk), .a(a), .b(b), .q(gold_q));
    demo_candidate gate (.clk(clk), .a(a), .b(b), .q(gate_q));

    always @(posedge clk) begin
        valid <= 1'b1;
        expected_q <= (a != b);
    end

    always @* begin
        if (valid) begin
            assert (gold_q == expected_q);
            assert (gate_q == gold_q);
        end
    end
endmodule

module demo_candidate(input wire clk, input wire a, input wire b, output reg q);
    always @(posedge clk) begin
`ifdef FORMAL_INJECT_BUG
        q <= a | b;
`else
        q <= (a | b) & ~(a & b);
`endif
    end
endmodule
