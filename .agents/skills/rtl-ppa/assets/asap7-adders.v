(* techmap_celltype = "$fa" *)
module rtl_ppa_asap7_fa (A, B, C, X, Y);
    parameter WIDTH = 1;
    parameter [WIDTH-1:0] _TECHMAP_CONSTMSK_A_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTMSK_B_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTMSK_C_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTVAL_A_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTVAL_B_ = 0;
    parameter [WIDTH-1:0] _TECHMAP_CONSTVAL_C_ = 0;
    input  [WIDTH-1:0] A, B, C;
    output [WIDTH-1:0] X, Y;

    genvar i;
    for (i = 0; i < WIDTH; i = i + 1) begin : bit_map
        localparam [2:0] MASK = {_TECHMAP_CONSTMSK_A_[i], _TECHMAP_CONSTMSK_B_[i], _TECHMAP_CONSTMSK_C_[i]};
        localparam [2:0] VALUE = {_TECHMAP_CONSTVAL_A_[i], _TECHMAP_CONSTVAL_B_[i], _TECHMAP_CONSTVAL_C_[i]};
        wire carry_n, sum_n;
        if (MASK == 3'b000) begin : fa
            `RTL_PPA_FA cell (.A(A[i]), .B(B[i]), .CI(C[i]), .CON(carry_n), .SN(sum_n));
        end else if ((MASK & VALUE) === 3'b000 &&
                     (MASK == 3'b100 || MASK == 3'b010 || MASK == 3'b001)) begin : ha
            `RTL_PPA_HA cell (.A(MASK[2] ? B[i] : A[i]), .B(MASK[0] ? B[i] : C[i]),
                              .CON(carry_n), .SN(sum_n));
        end else begin : reduced
            assign carry_n = ~((A[i] & B[i]) | (A[i] & C[i]) | (B[i] & C[i]));
            assign sum_n = ~(A[i] ^ B[i] ^ C[i]);
        end
        // ASAP7 sum and carry outputs are active low.
        assign X[i] = ~carry_n;
        assign Y[i] = ~sum_n;
    end
endmodule
