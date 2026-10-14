module TopModule (
    input  [15:0] in,
    output [15:0] out
);
    reg [15:0] out_reg;

    always @(*) begin
        out_reg = 16'b0;
        if (in != 0) begin
            for (int i = 15; i >= 0; i--) begin
                if (in[i] == 1'b1) begin
                    out_reg[i] = 1'b1;
                    break;
                end
            end
        end
    end

    assign out = out_reg;
endmodule