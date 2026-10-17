module TopModule (
    input  [3:0] gray,
    output [3:0] bin
);
    // Intermediate signals for XOR operations
    wire [2:0] xor_signals_3;
    wire [2:0] xor_signals_2;
    wire [1:0] xor_signals_1;
    wire [0:0] xor_signals_0;

    // Calculate b3 directly from g3
    assign bin[3] = gray[3];

    // Calculate b2 as XOR of g3 and g2
    assign xor_signals_3[2] = gray[3];
    assign xor_signals_3[1] = gray[2];
    assign xor_signals_3[0] = gray[1];
    assign bin[2] = xor_signals_3[2] ^ xor_signals_3[1] ^ xor_signals_3[0];

    // Calculate b1 as XOR of g2 and g1
    assign xor_signals_2[2] = gray[2];
    assign xor_signals_2[1] = gray[1];
    assign xor_signals_2[0] = gray[0];
    assign bin[1] = xor_signals_2[2] ^ xor_signals_2[1] ^ xor_signals_2[0];

    // Calculate b0 as XOR of g1 and g0
    assign xor_signals_1[1] = gray[1];
    assign xor_signals_1[0] = gray[0];
    assign bin[0] = xor_signals_1[1] ^ xor_signals_1[0];

    // Corrected calculation for bin[0]
    assign xor_signals_0[0] = gray[0];
    assign bin[0] = xor_signals_0[0];
endmodule