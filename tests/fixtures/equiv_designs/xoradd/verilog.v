// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: 32-bit XOR plus add. Wide arithmetic that used to hit the 120 s Yosys cap.
`default_nettype none
module xoradd (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [31:0] acc;
  always @(posedge clk) begin
    if (!rst_n) acc <= 32'd0;
    else acc <= (acc ^ {4{ui_in}}) + {24'd0, uio_in};
  end
  assign uo_out = acc[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ena};
endmodule
