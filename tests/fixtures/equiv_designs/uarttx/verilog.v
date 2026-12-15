// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: UART transmitter. The frame shifts in a constant stop bit; pairing can end as
// unproven_points. Run gate-level simulation if the proof does not close.
`default_nettype none
module uarttx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [9:0] sh;
  logic busy;
  always @(posedge clk) begin
    if (!rst_n) begin sh <= 10'b11_1111_1111; busy <= 1'b0; end
    else if (!busy && ui_in[0]) begin
      sh <= {1'b1, uio_in, 1'b0};
      busy <= 1'b1;
    end else if (busy) begin
      sh <= {1'b1, sh[9:1]};
      if (sh[9:1] == 9'b1_1111_1111) busy <= 1'b0;
    end
  end
  assign uo_out = {6'd0, busy, sh[0]};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in[7:1], ena};
endmodule
