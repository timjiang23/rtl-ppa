// Functional models of the RVT latch-based ICGs selected by this fixture.
module ICGx1_ASAP7_6t_R (input CLK, ENA, SE, output GCLK);
    reg en_q;
    always @(CLK or ENA or SE)
        if (!CLK) en_q = ENA | SE;
    assign GCLK = CLK & en_q;
endmodule

module ICGx1_ASAP7_75t_R (input CLK, ENA, SE, output GCLK);
    ICGx1_ASAP7_6t_R model (.CLK(CLK), .ENA(ENA), .SE(SE), .GCLK(GCLK));
endmodule
