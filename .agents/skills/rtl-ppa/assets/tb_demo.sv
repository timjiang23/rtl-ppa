`timescale 1ns/1ps
module tb_demo;
    reg clk = 0;
    reg a = 0;
    reg b = 0;
    wire q;
    string dump_path;

    demo dut (.clk(clk), .a(a), .b(b), .q(q));

    always #5 clk = ~clk;

    task automatic check(input bit x, input bit y);
        @(negedge clk);
        {a, b} = {x, y};
        @(posedge clk);
        #1;
        if (q !== (x ^ y))
            $fatal(1, "a=%b b=%b q=%b expected=%b", x, y, q, x ^ y);
    endtask

    initial begin
        if ($value$plusargs("dump=%s", dump_path)) begin
            $dumpfile(dump_path);
            $dumpvars(0, dut);
        end
        check(0, 0);
        check(0, 1);
        check(1, 0);
        check(1, 1);
        $display("PASS");
        $finish;
    end

    initial begin
        #100;
        $fatal(1, "testbench timed out");
    end
endmodule
