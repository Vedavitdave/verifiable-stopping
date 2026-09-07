module TopModule (
    input x,
    input y,
    output z
);
    assign z = ~(x & y);  // z is 1 when both x and y are 0, otherwise 0
endmodule