module TopModule (
    input  x,
    input  y,
    output reg z
);

reg [2:0] count; // Counter to count 5ns
reg state;       // State to store whether we are in the counting phase

always @(posedge x or posedge y) begin
    if (x == 1'b0 && y == 1'b0) begin
        state <= 1'b1; // Start counting when both x and y are low
        count <= 3'd0;
    end else if (state) begin
        if (count < 3'd5)
            count <= count + 1;
        else begin
            state <= 1'b0; // Reset state after counting
            z <= x & y;     // Set z based on the new values of x and y
        end
    end else begin
        z <= 1'b1; // If not in counting phase, keep z high
    end
end

endmodule