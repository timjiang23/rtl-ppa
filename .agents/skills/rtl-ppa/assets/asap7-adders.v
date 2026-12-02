(* techmap_celltype = "$fa", techmap_priority = -100 *)
module _00_rtl_ppa_asap7_fa (A, B, C, X, Y);
    parameter WIDTH = 1;
    parameter [WIDTH-1:0] _TECHMAP_CONSTMSK_C_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTVAL_C_ = 0;
    input  [WIDTH-1:0] A, B, C;
    output [WIDTH-1:0] X, Y;

    genvar i;
    for (i = 0; i < WIDTH; i = i + 1) begin : bitslice
        wire carry_n, sum_n;

        if (_TECHMAP_CONSTMSK_C_[i] && _TECHMAP_CONSTVAL_C_[i] == 1'b0) begin : ha
            `RTL_PPA_HA cell (.A(A[i]), .B(B[i]), .CON(carry_n), .SN(sum_n));
        end else begin : fa
            `RTL_PPA_FA cell (.A(A[i]), .B(B[i]), .CI(C[i]), .CON(carry_n), .SN(sum_n));
        end

        // ASAP7 adder outputs are active low.
        assign X[i] = ~carry_n;
        assign Y[i] = ~sum_n;
    end
endmodule
