module TopModule (
    input  [15:0] in,
    output [15:0] out
);
    assign out = in ? (1 << $clog2(in + 1)) : 0;
endmodule