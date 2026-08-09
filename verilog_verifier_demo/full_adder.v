// The "candidate answer" — imagine an LLM wrote this module.
// A full adder: sum = a XOR b XOR cin ; cout = majority(a,b,cin).
module full_adder(input a, input b, input cin, output sum, output cout);
    assign sum  = a ^ b ^ cin;
    assign cout = (a & b) | (a & cin) | (b & cin);
endmodule
