module TopModule (
    input x,
    input y,
    output z
);
    assign z = (x | y);  // Corrected assignment to match the specified behavior
endmodule