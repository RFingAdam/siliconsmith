// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: an indexed part-select v[k +: 2] whose covering interval stays inside 8 bits.
`default_nettype none
module selplus (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  /* verilator lint_off UNUSEDSIGNAL */
  /* verilator lint_off WIDTHTRUNC */
  function automatic [1:0] lo(input [7:0] v, input [2:0] k);
    lo = v[k +: 2];
  endfunction
  /* verilator lint_on WIDTHTRUNC */
  /* verilator lint_on UNUSEDSIGNAL */
  assign uo_out = {6'd0, lo(8'hA5, 3'd0)};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in, uio_in, ena, clk, rst_n};
endmodule
