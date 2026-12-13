// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of posarr: a positional connection to a concat Yosys cannot place.
`default_nettype none
module posarrx_inv (input wire [7:0] d, output wire [7:0] q);
  assign q = ~d;
endmodule

module posarrx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  wire [7:0] arr [0:0];
  posarrx_inv u (ui_in, {arr[0]});
  assign uo_out = arr[0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
