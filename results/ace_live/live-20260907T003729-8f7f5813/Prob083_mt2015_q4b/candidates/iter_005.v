module TopModule (
    input x,
    input y,
    output z
);

reg z;

always @(x or y) begin
    if (x == 1'b0 && y == 1'b0) begin
        z = 1'b1;
    end else if (x == 1'b1 && y == 1'b0 || x == 1'b0 && y == 1'b1) begin
        z = 1'b0;
    end else if (x == 1'b1 && y == 1'b1) begin
        z = 1'b1;
    end
end

initial begin
    // Simulation waveform initialization
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b0;
    #5; z = 1'b0;
    #5; z = 1'b0;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b1;
    #5; z = 1'b0;
    #5; z = 1'b0;
    #5; z = 1'b0;
    #5; z = 1'b0;
end

endmodule