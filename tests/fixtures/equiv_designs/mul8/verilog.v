// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: 8×8 multiply. The check grows the proof budget with cell count so this can finish on an idle host.
`default_nettype none
module mul8 (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] a, b;
  logic [15:0] p;
  always @(posedge clk) begin
    if (!rst_n) begin a <= 8'd0; b <= 8'd0; p <= 16'd0; end
    else begin a <= ui_in; b <= uio_in; p <= a * b; end
  end
  assign uo_out = p[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
