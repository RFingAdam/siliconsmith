// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: a 4-entry FIFO. Stage 1 pairing plus a short referee when induction closed.
`default_nettype none
module fifo4 (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] mem [0:3];
  logic [1:0] wptr, rptr;
  logic [7:0] q;
  always @(posedge clk) begin
    if (!rst_n) begin wptr <= 2'd0; rptr <= 2'd0; q <= 8'd0; end
    else begin
      if (ui_in[0]) begin mem[wptr] <= {ui_in[7:1], 1'b0}; wptr <= wptr + 2'd1; end
      if (ui_in[1]) begin q <= mem[rptr]; rptr <= rptr + 2'd1; end
    end
  end
  assign uo_out = q;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
