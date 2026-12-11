// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: the design's own clog2() of a plain number in a generate if.
`default_nettype none
module cloggen (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic integer clog2(input integer value);
    integer i; begin clog2 = 0; for (i = 0; i < 32; i++) if ((1 << i) < value) clog2 = i + 1; end
  endfunction
  if (clog2(8) == 4) begin : g
    assign uo_out = ui_in;
  end else begin : g
    assign uo_out = ~ui_in;
  end
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
