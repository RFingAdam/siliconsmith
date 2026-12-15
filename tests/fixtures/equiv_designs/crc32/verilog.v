// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: bytewise CRC-32. Stage 4 used to hit the time limit; the cell-count budget gives it more.
`default_nettype none
module crc32 (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  function automatic [31:0] step(input [31:0] c, input [7:0] b);
    step = c;
    for (int i = 0; i < 8; i++)
      step = (step[0] ^ b[i]) ? (step >> 1) ^ 32'hEDB88320 : (step >> 1);
  endfunction
  logic [31:0] c;
  always @(posedge clk) begin
    if (!rst_n) c <= 32'hFFFF_FFFF;
    else c <= step(c, ui_in);
  end
  assign uo_out = c[7:0];
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena};
endmodule
