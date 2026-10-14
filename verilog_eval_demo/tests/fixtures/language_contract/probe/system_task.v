module TopModule(input [3:0] a, output [3:0] y);
  assign y = a;
  always @* $display("a=%b", a);
endmodule
