module TopModule(input [3:0] a, output reg [2:0] y);
  integer k;
  always @* begin
    y = 3'd0;
    for (k = 0; k < 4; k = k + 1) begin if (!a[k]) continue; y = y + 3'd1; end
  end
endmodule
