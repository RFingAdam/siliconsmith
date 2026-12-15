// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: CRC-8 plus a byte sum. Stage 4 used to hit the time limit on a busy host.
`default_nettype none
module crc8sum (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic [7:0] crc8(input [7:0] c, input [7:0] d);
    crc8 = c ^ d;
    for (int i = 0; i < 8; i++) crc8 = crc8[7] ? {crc8[6:0], 1'b0} ^ 8'h07 : {crc8[6:0], 1'b0};
  endfunction
  logic [7:0] c, s;
  always @(posedge clk) begin
    if (!rst_n) begin c <= 8'd0; s <= 8'd0; end
    else begin c <= crc8(c, ui_in); s <= s + ui_in; end
  end
  assign uo_out = c ^ s;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena};
endmodule
