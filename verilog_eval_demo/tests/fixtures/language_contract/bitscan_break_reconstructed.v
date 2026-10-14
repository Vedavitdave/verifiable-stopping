// RECONSTRUCTED regression fixture (not a pilot-a-r1 candidate): the shape the D-86 diagnosis
// points to -- a scan loop that leaves with the SystemVerilog `break` jump statement.
// Icarus -g2012 accepts it; Yosys `read_verilog -sv` treats `break` as an unknown task call.
module TopModule(input [15:0] in, output reg [15:0] out);
  integer k;
  always @* begin
    out = 16'd0;
    for (k = 15; k >= 0; k = k - 1) begin
      if (in[k]) begin
        out[k] = 1'b1;
        break;
      end
    end
  end
endmodule
