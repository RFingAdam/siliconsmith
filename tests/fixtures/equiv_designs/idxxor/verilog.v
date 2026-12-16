// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 legal: a 3-bit argument XOR 0 stays inside an 8-bit vector.
`default_nettype none
module idxxor (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic [0:0] pick(input [7:0] v, input [2:0] k);
    pick = v[k ^ 3'd0];
  endfunction
  assign uo_out = {7'd0, pick(8'hA5, 3'd4)};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in, uio_in, ena, clk, rst_n};
endmodule
