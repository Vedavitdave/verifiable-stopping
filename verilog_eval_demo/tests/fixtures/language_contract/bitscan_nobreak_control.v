// Control fixture: the same behaviour written without a jump statement (ascending scan,
// the last set bit wins). Expected: Icarus PASS and Yosys EQUIVALENT to the bitscan reference.
module TopModule(input [15:0] in, output reg [15:0] out);
  integer k;
  always @* begin
    out = 16'd0;
    for (k = 0; k < 16; k = k + 1)
      if (in[k]) out = 16'd1 << k;
  end
endmodule
