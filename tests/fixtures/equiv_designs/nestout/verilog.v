// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of nestok: nested call, 3-bit index into 4 bits.
`default_nettype none
module nestout (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off UNUSEDSIGNAL */
  /* verilator lint_off WIDTHTRUNC */
  function automatic [0:0] getb(input [3:0] v, input [2:0] k);
    getb = v[k];
  endfunction
  function automatic [7:0] mask(input [3:0] v, input [2:0] k);
    mask = {7'd0, getb(v, k)};
  endfunction
  /* verilator lint_on WIDTHTRUNC */
  /* verilator lint_on UNUSEDSIGNAL */
  assign uo_out = mask(4'hA, 3'd2);
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in, uio_in, ena, clk, rst_n};
endmodule
