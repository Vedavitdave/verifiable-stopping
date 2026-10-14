module TopModule(
    input [15:0] in,
    output reg [15:0] out
);
    always @(*) begin
        out = 16'b0;
        if (in != 0) begin
            for (integer i = 15; i >= 0; i--) begin
                if (in[i] == 1) begin
                    out[i] = 1;
                    break;
                end
            end
        end
    end
endmodule