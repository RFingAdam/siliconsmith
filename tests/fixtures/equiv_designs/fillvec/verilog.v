// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: a loop fills a vector bit by bit, then a read after the loop.
// The fill lives in a function: json-only still false-refuses the always-block form
// (the tree unit test is that form). A function body is not an early_read always.
`default_nettype none
module fillvec (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off WIDTHTRUNC */
  function automatic [7:0] fill(input [7:0] v);
    integer i;
    fill = 8'd0;
    for (i = 0; i < 8; i = i + 1) fill[i] = v[i];
  endfunction
  /* verilator lint_on WIDTHTRUNC */
  assign uo_out = fill(ui_in);
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
