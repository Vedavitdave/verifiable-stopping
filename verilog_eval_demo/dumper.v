// Waveform tap for the VerilogEval harness.
//
// Compiled ALONGSIDE the official testbench, never edited into it, so all 156
// testbenches stay byte-identical to the VerilogEval release. Add `-s dumper`
// and this file to the iverilog command line:
//
//   iverilog -Wall -Winfloop -Wno-timescale -g2012 -s tb -s dumper \
//            -o sim <candidate>.v <prob>_test.sv <prob>_ref.sv dumper.v
//
// NOTE: local iverilog is v13, which rejects the $dumpfile/$dumpvars lines that
// shipped inside the testbenches -- which is why those lines were stripped and
// why nothing currently emits waveforms. Keeping the tap in its own module
// sidesteps that entirely and leaves the testbenches untouched. Verified working
// on iverilog v12 (the version VerilogEval targets).
module dumper;
  initial begin
    $dumpfile("wave.vcd");
    $dumpvars(0, tb);
  end
endmodule
