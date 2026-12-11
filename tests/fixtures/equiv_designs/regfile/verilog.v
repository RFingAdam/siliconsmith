// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: a small register file. Budget grows with cell count.
`default_nettype none
module regfile (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] mem [0:3];
  logic [1:0] ra, wa;
  logic [7:0] wd, rd;
  always @(posedge clk) begin
    if (!rst_n) begin ra <= 2'd0; wa <= 2'd0; wd <= 8'd0; end
    else begin
      ra <= ui_in[1:0]; wa <= ui_in[3:2]; wd <= {ui_in[7:4], uio_in[3:0]};
      mem[wa] <= wd;
    end
  end
  always @* rd = mem[ra];
  assign uo_out = rd;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
