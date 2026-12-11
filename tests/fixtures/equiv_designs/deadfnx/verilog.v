// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of deadfn: the same computed local in a function that is called.
`default_nettype none
module deadfnx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic integer h(input integer a);
    localparam M = 1 << 32;
    h = a + M;
  endfunction
  // Yosys 0.62 cannot parse a bit-select on a function-call result.
  wire [31:0] r;
  assign r = h(32'd3);
  assign uo_out = r[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, r[31:8], ui_in, uio_in, ena, clk, rst_n};
endmodule
