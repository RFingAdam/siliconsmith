// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: 8-bit multiply-accumulate. The check grows the proof budget with cell count.
`default_nettype none
module mulacc (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] a, b;
  logic [15:0] acc;
  always @(posedge clk) begin
    if (!rst_n) begin a <= 8'd0; b <= 8'd0; acc <= 16'd0; end
    else begin a <= ui_in; b <= uio_in; acc <= acc + {8'd0, a} * {8'd0, b}; end
  end
  assign uo_out = acc[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ena};
endmodule
