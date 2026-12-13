// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: 5'(a + b) with only signal arguments (function inputs are not constants).
`default_nettype none
module sigsum (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off WIDTHEXPAND */
  function automatic [4:0] sum5(input [3:0] a, input [3:0] b);
    sum5 = 5'(a + b);
  endfunction
  /* verilator lint_on WIDTHEXPAND */
  assign uo_out = {3'd0, sum5(ui_in[3:0], ui_in[7:4])};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
