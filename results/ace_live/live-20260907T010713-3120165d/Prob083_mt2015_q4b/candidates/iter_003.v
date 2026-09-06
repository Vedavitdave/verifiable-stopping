module TopModule(
    input x,
    input y,
    output z
);
reg z;

always @(x or y) begin
    if (x == 1 && y == 1)
        z = 1;
    else if (x == 0 && y == 1)
        z = 0;
    else if (y == 0)
        z = 1;
end

initial begin
    $monitor("time %t x %b y %b z %b", $time, x, y, z);
end

endmodule