module TopModule(input [3:0] a, output reg [3:0] y);
  initial y = 4'd0;
  always @* y = a;
endmodule
