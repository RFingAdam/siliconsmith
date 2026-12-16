// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of sigsum: the same function is also called with constants that carry.
`default_nettype none
module sigsumx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off WIDTHEXPAND */
  function automatic [4:0] sum5(input [3:0] a, input [3:0] b);
    sum5 = 5'(a + b);
  endfunction
  /* verilator lint_on WIDTHEXPAND */
  localparam [3:0] LAST = 4'd15;
  localparam [4:0] K = sum5(LAST, 4'd1);
  assign uo_out = {3'd0, sum5(ui_in[3:0], ui_in[7:4])} ^ {3'd0, K};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
