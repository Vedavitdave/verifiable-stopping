module TopModule (
    input x,
    input y,
    output wire z
);
    reg z_reg;
    always @(posedge x or posedge y) begin
        if (x == 1'b0 && y == 1'b0)
            z_reg <= 1'b1;
        else if (x == 1'b1 && y == 1'b0)
            z_reg <= 1'b0;
        else if (x == 1'b0 && y == 1'b1)
            z_reg <= 1'b0;
        else if (x == 1'b1 && y == 1'b1)
            z_reg <= 1'b1;
    end
    assign z = z_reg;
endmodule