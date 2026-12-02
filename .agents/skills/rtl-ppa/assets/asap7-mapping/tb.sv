`timescale 1ps/1ps
module tb_mapping;
    reg clk = 0, rst = 0, en = 1;
    reg [3:0] a = 0, b = 0, c = 0;
    wire [7:0] q_en;
    wire [3:0] q_sync, q_neg;
    reg [7:0] expected_en;
    reg [3:0] expected_sync;

    mapping_demo dut (.*);

    initial begin
        for (int i = 0; i < 128; i++) begin
            a = i;
            b = i / 5;
            c = i / 7;
            en = (i % 3 != 2);
            rst = (i % 5 == 1);
            if (en) expected_en = a * b + c;
            expected_sync = rst ? 4'b0 : a;
            #500 clk = 1;
            #100;
            if (q_en !== expected_en || q_sync !== expected_sync)
                $fatal(1, "rising-edge mismatch at cycle %0d: q_en=%h q_sync=%h", i, q_en, q_sync);
            #400 clk = 0;
            #100;
            if (q_neg !== b)
                $fatal(1, "falling-edge mismatch at cycle %0d: q_neg=%h", i, q_neg);
        end
        $display("PASS");
        $finish;
    end
endmodule
