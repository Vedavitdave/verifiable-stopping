// A WRONG candidate answer — same module name, but with bugs.
// The verifier should catch this and report FAIL.
module full_adder(input a, input b, input cin, output sum, output cout);
    assign sum  = a ^ b;        // BUG: ignores cin
    assign cout = (a & b);      // BUG: incomplete carry logic
endmodule
