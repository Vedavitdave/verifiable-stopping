module TopModule(input [3:0] a, output reg [1:0] y);
  always @* begin
    casez (a)
      4'b1???: y = 2'd3;
      4'b01??: y = 2'd2;
      4'b001?: y = 2'd1;
      default: y = 2'd0;
    endcase
  end
endmodule
