// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of idxok: i <= $bits(v) covers bit 8 of an 8-bit vector.
`default_nettype none
module idxout (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off WIDTHTRUNC */
  function automatic [7:0] even(input [7:0] v);
    integer i;
    even = 8'd0;
    for (i = 0; i <= $bits(v); i = i + 2) if (v[i]) even = even + 8'd1;
  endfunction
  /* verilator lint_on WIDTHTRUNC */
  assign uo_out = even(8'hAA);
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in, uio_in, ena, clk, rst_n};
endmodule
