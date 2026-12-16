// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of posarr: a concat of bits of a wire array, not a positional `arr[0]`
// port. Yosys keeps a process for the concat; the check cannot place `{` or `assign`.
`default_nettype none
module posarrx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  wire [7:0] arr [0:0];
  assign {arr[0][0], arr[0][7:1]} = ~ui_in;
  assign uo_out = arr[0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
