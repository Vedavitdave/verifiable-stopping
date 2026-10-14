module TopModule(input [3:0] a, output reg [2:0] y);
  always @* begin
    y = 3'd0;
    for (int k = 0; k < 4; k++) if (a[k]) y += 3'd1;
  end
endmodule
