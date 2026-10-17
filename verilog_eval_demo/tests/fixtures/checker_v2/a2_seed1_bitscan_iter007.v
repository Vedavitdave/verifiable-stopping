module TopModule (
    input  [15:0] in,  // 16-bit input
    output [15:0] out  // 16-bit output
);

// Initialize output to 0
assign out = 16'b0;

// Check each bit and set the corresponding bit in the output
assign out[15] = (in[15] == 1'b1) ? 1'b1 : out[15];
assign out[14] = (in[14] == 1'b1) ? 1'b1 : out[14];
assign out[13] = (in[13] == 1'b1) ? 1'b1 : out[13];
assign out[12] = (in[12] == 1'b1) ? 1'b1 : out[12];
assign out[11] = (in[11] == 1'b1) ? 1'b1 : out[11];
assign out[10] = (in[10] == 1'b1) ? 1'b1 : out[10];
assign out[9]  = (in[9]  == 1'b1) ? 1'b1 : out[9];
assign out[8]  = (in[8]  == 1'b1) ? 1'b1 : out[8];
assign out[7]  = (in[7]  == 1'b1) ? 1'b1 : out[7];
assign out[6]  = (in[6]  == 1'b1) ? 1'b1 : out[6];
assign out[5]  = (in[5]  == 1'b1) ? 1'b1 : out[5];
assign out[4]  = (in[4]  == 1'b1) ? 1'b1 : out[4];
assign out[3]  = (in[3]  == 1'b1) ? 1'b1 : out[3];
assign out[2]  = (in[2]  == 1'b1) ? 1'b1 : out[2];
assign out[1]  = (in[1]  == 1'b1) ? 1'b1 : out[1];
assign out[0]  = (in[0]  == 1'b1) ? 1'b1 : out[0];

endmodule