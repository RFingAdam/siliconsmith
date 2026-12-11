// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: a two-state loop index with a packed range in the for header.
`default_nettype none
module forbit (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] y;
  always_comb begin
    y = '0;
    // The header is 4 bits; the 8-bit vectors need a 3-bit index (WIDTHTRUNC otherwise).
    for (bit [3:0] i = 0; i < 8; i++) y[i[2:0]] = ui_in[~i[2:0]];
  end
  assign uo_out = y;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
