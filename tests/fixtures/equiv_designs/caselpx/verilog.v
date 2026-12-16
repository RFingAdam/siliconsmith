// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of caselp: a default that does not write t, then a read of t.
`default_nettype none
module caselpx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  localparam S0 = 2'd0, S1 = 2'd1, S2 = 2'd2;
  logic [7:0] t, y;
  always @(*) begin
    y = 8'd0;
    case (ui_in[1:0])
      S0: t = 8'd0;
      S1: t = ui_in;
      S2: t = ~ui_in;
      default: y = 8'd9;
    endcase
    y = t;
  end
  assign uo_out = y;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
