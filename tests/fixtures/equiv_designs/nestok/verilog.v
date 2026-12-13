// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: a nested call whose inner select is proven inside the range.
`default_nettype none
module nestok (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic [0:0] getb(input [7:0] v, input [2:0] k);
    getb = v[k];
  endfunction
  function automatic [7:0] mask(input [7:0] v, input [2:0] k);
    mask = {7'd0, getb(v, k)};
  endfunction
  assign uo_out = mask(8'hA5, 3'd4);
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in, uio_in, ena, clk, rst_n};
endmodule
