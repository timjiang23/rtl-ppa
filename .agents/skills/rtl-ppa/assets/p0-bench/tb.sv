module tb;
    reg [63:0] a, b, c;
    reg sel;
    wire [7:0] add8, control;
    wire [15:0] add16, mac, fma;
    wire [31:0] add32;
    wire [63:0] add64;
    wire [16:0] sub17;
    wire [11:0] us;
    wire signed [11:0] ss;
    wire [8:0] trunc9;
    wire [12:0] dot;
    wire tiny;
    datapath dut (.*);
    task check;
        reg [15:0] exp_mac, exp_fma;
        reg signed [11:0] exp_ss;
        reg [12:0] exp_dot;
        begin
            #1;
            exp_mac = a[7:0] * b[7:0] + c[15:0];
            exp_fma = a[7:0] * c[7:0] + b[15:0] + c[31:16];
            exp_ss = $signed(a[11:6]) * $signed(b[11:6]);
            exp_dot = a[3:0] * b[3:0] + a[7:4] * c[7:4] + b[11:8] * c[11:8];
            if ({add8, add16, add32, add64, sub17, us, ss, trunc9, dot, mac, fma, control, tiny} !==
                {8'(a+b), 16'(a+b), 32'(a+b), 64'(a+b), 17'(a-c),
                 12'(a[5:0]*b[5:0]), exp_ss, 9'(a[20:14]*c[4:0]), exp_dot, exp_mac,
                 exp_fma, (sel ? (a[7:0]^c[7:0]) : (b[7:0]&c[7:0])), 1'(a[0]+c[0])})
                $fatal(1, "Datapath mismatch");
        end
    endtask
    initial begin
        a = 0; b = 0; c = 0; sel = 0; check;
        a = '1; b = '1; c = 1; sel = 1; check;
        a = 64'h800; b = 64'h800; c = '1; check;
        for (int i=0; i<200; i++) begin
            a = {$random,$random}; b = {$random,$random}; c = {$random,$random};
            sel = i[0]; check;
        end
        $display("PASS");
        $finish;
    end
endmodule
