module TopModule(input [3:0] a, output reg [2:0] y);
  integer k;
  always @* begin
    y = 3'd0; k = 0;
    while (k < 4) begin if (a[k]) y = y + 3'd1; k = k + 1; end
  end
endmodule
