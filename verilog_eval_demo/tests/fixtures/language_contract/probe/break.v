module TopModule(input [3:0] a, output reg [1:0] y);
  integer k;
  always @* begin
    y = 2'd0;
    for (k = 0; k < 4; k = k + 1) if (a[k]) begin y = k[1:0]; break; end
  end
endmodule
