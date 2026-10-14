module TopModule(input [3:0] a, output [2:0] y);
  function [2:0] count(input [3:0] v);
    integer k;
    begin
      count = 3'd0;
      for (k = 0; k < 4; k = k + 1) if (v[k]) count = count + 3'd1;
      return count;
    end
  endfunction
  assign y = count(a);
endmodule
