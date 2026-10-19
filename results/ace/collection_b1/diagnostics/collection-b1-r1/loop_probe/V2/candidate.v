module TopModule (
    input [7:0] a,
    output reg [7:0] y
);

    integer i;
    integer lowest_1_bit_pos;

    // Initialize output to 0
    always @(*) begin
        y = 0;

        lowest_1_bit_pos = 0;
        // Find the position of the lowest 1 bit
        for (i = 0; i < 8; i = i + 1) begin
            if (a[i] == 1) begin
                lowest_1_bit_pos = i;
                i = 8;  // Exit the loop
            end
        end

        // Construct the output
        if (a == 0) begin
            y = 255;  // All bits set to 1
        end else begin
            for (i = 0; i < 8; i = i + 1) begin
                if (i < lowest_1_bit_pos) y[i] = 1;
            end
        end
    end

endmodule