module TopModule (
    input x,
    input y,
    output z
);
    reg z;

    always @(x or y) begin
        if (x == 1 && y == 1) begin
            z = 1;
        end else if (x == 1 || y == 1) begin
            z = 0;
        end else begin
            z = 1;
        end
    end
endmodule