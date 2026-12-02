module tb_multiplier;
    reg signed [4:0] a;
    reg signed [6:0] b;
    wire signed [10:0] q;
    reg signed [10:0] expected;
    multiplier dut (.*);
    initial begin
        for (int i = -16; i < 16; i++)
            for (int j = -64; j < 64; j++) begin
                a = i; b = j; expected = i * j;
                #1;
                if (q !== expected) $fatal(1, "signed product mismatch (%0d, %0d)", i, j);
            end
        $display("PASS");
        $finish;
    end
endmodule

module tb_unsigned_multiplier;
    reg [4:0] a;
    reg [6:0] b;
    wire [8:0] q;
    reg [8:0] expected;
    unsigned_multiplier dut (.*);
    initial begin
        for (int i = 0; i < 32; i++)
            for (int j = 0; j < 128; j++) begin
                a = i; b = j; expected = i * j;
                #1;
                if (q !== expected) $fatal(1, "truncated product mismatch (%0d, %0d)", i, j);
            end
        $display("PASS");
        $finish;
    end
endmodule

module tb_register_reset;
    reg clk = 0, rst = 1, en = 1;
    reg [3:0] d = 15;
    wire [3:0] q;
    register_reset dut (.*);
    task cycle(input [3:0] expected);
        #1 clk = 1;
        #1;
        if (q !== expected) $fatal(1, "reset / enable mismatch: %h != %h", q, expected);
        clk = 0;
    endtask
    initial begin
        cycle(0); rst = 0; cycle(15);
        en = 0; d = 3; cycle(15);
        rst = 1; cycle(0);
        rst = 0; en = 1; cycle(3);
        $display("PASS");
        $finish;
    end
endmodule
