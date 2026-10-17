module TopModule (
    input  [15:0] in,
    output [15:0] out
);

wire [15:0] msb_pos;
assign msb_pos = (in[15]) ? 16'd15 :
                 (in[14]) ? 16'd14 :
                 (in[13]) ? 16'd13 :
                 (in[12]) ? 16'd12 :
                 (in[11]) ? 16'd11 :
                 (in[10]) ? 16'd10 :
                 (in[9])  ? 16'd9  :
                 (in[8])  ? 16'd8  :
                 (in[7])  ? 16'd7  :
                 (in[6])  ? 16'd6  :
                 (in[5])  ? 16'd5  :
                 (in[4])  ? 16'd4  :
                 (in[3])  ? 16'd3  :
                 (in[2])  ? 16'd2  :
                 (in[1])  ? 16'd1  :
                 16'd0;

assign out = (msb_pos != 16'd0) ? 1 << msb_pos : 16'b0;

endmodule