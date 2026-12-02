`timescale 1ps/1ps
module tb;
    reg clk = 0;
    always #500 clk = ~clk;
    reg [63:0] a, b, c, d;
    reg [63:0] expected, pending;
    reg [15:0] expected_side, pending_side;
    string trace;
    integer i;

`ifdef TEST_ADD64
    wire [63:0] q;
    wire [15:0] side;
    add64 dut(clk, a, b, c[15:0], d[15:0], q, side);
    wire [63:0] result = a + b;
`elsif TEST_MUL24
    wire [47:0] q;
    mul24 dut(clk, a[23:0], b[23:0], q);
    wire [47:0] product = $signed(a[23:0]) * $signed(b[23:0]);
    wire [63:0] result = {16'b0, product};
`elsif TEST_MUL32
    wire [63:0] q;
    mul32 dut(clk, a[31:0], b[31:0], q);
    wire [63:0] result = a[31:0] * b[31:0];
`elsif TEST_MAC24
    wire [47:0] q;
    mac24 dut(clk, a[23:0], b[23:0], c[47:0], q);
    wire [47:0] product = $signed(a[23:0]) * $signed(b[23:0]) + $signed(c[47:0]);
    wire [63:0] result = {16'b0, product};
`elsif TEST_DOT8
    wire [17:0] q;
    dot8 dut(clk, a[31:0], b[31:0], q);
    integer signed lane;
    integer signed dot;
    always @* begin
        dot = 0;
        for (lane = 0; lane < 4; lane = lane + 1)
            dot = dot + $signed(a[8*lane+:8]) * $signed(b[8*lane+:8]);
    end
    wire [63:0] result = {46'b0, dot[17:0]};
`elsif TEST_SUM4
    wire [25:0] q;
    sum4 dut(clk, a[23:0], b[23:0], c[23:0], d[23:0], q);
    wire [63:0] result = {40'b0, a[23:0]} + b[23:0] + c[23:0] + d[23:0];
`endif

    initial begin
        if ($value$plusargs("vcd=%s", trace)) begin
            $dumpfile(trace);
            $dumpvars(0, dut);
        end
        for (i = 0; i < 260; i = i + 1) begin
            @(negedge clk);
            case (i)
                0: begin a = 0; b = -1; c = 0; d = -1; end
                1: begin a = -1; b = -1; c = -1; d = -1; end
                2: begin a = 64'h8080808080808080; b = a; c = a; d = a; end
                3: begin a = 64'h8000000080800000; b = -1; c = -1; d = 1; end
                default: begin
                    a = {$random, $random}; b = {$random, $random};
                    c = {$random, $random}; d = {$random, $random};
                end
            endcase
            #1;
            pending = result;
            pending_side = c[15:0] + d[15:0];
            @(posedge clk);
            #1;
            if (i > 0 && {q} !== expected)
                $fatal(1, "q vector %0d expected %h, got %h", i - 1, expected, q);
`ifdef TEST_ADD64
            if (i > 0 && side !== expected_side)
                $fatal(1, "side vector %0d expected %h, got %h", i - 1, expected_side, side);
`endif
            expected = pending;
            expected_side = pending_side;
        end
        $display("PASS");
        $finish;
    end
endmodule
