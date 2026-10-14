module TopModule(input [3:0] a, output [3:0] y);
  genvar g;
  generate for (g = 0; g < 4; g = g + 1) begin : rev
    assign y[g] = a[3 - g];
  end endgenerate
endmodule
