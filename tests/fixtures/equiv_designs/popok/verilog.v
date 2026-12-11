// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: a plain popcount. Yosys 0.62 unsigned vs simulator signed only matters mixed with a signed operand.
`default_nettype none
module popok (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  // $countones is an unsized integer; a concat of it fails Verilator WIDTHCONCAT.
  wire [31:0] ones;
  assign ones = $countones(ui_in);
  assign uo_out = ones[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ones[31:8], uio_in, ena, clk, rst_n};
endmodule
