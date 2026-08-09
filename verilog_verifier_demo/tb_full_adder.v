// THE VERIFIER.
// It drives every possible input, computes the correct answer independently
// (a + b + cin), compares against the candidate module, and prints PASS/FAIL.
// This pass/fail is the real "verifier signal" that replaces the made-up
// success_prob in our harness.
`timescale 1ns/1ps
module tb;
    reg  a, b, cin;
    wire sum, cout;
    integer i;
    integer errors;
    reg  exp_sum, exp_cout;

    // instantiate the candidate module (whichever .v we compile with)
    full_adder dut(.a(a), .b(b), .cin(cin), .sum(sum), .cout(cout));

    initial begin
        errors = 0;
        for (i = 0; i < 8; i = i + 1) begin
            {a, b, cin} = i[2:0];          // try all 8 input combinations
            #1;                             // let the logic settle
            {exp_cout, exp_sum} = a + b + cin;   // the independent reference answer
            if (sum !== exp_sum || cout !== exp_cout) begin
                errors = errors + 1;
                $display("MISMATCH a=%b b=%b cin=%b : got sum=%b cout=%b, expected sum=%b cout=%b",
                          a, b, cin, sum, cout, exp_sum, exp_cout);
            end
        end
        if (errors == 0)
            $display("RESULT: PASS (all 8 cases correct)");
        else
            $display("RESULT: FAIL (%0d mismatches)", errors);
        $finish;
    end
endmodule
