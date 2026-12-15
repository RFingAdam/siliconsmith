// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #68: a beginner case FSM that synthesis may re-encode (one-hot). If unproven_points, run
// gate-level simulation (run_tests with gl=True).
`default_nettype none
module fsmoh (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  localparam [1:0] S0 = 2'd0, S1 = 2'd1, S2 = 2'd2, S3 = 2'd3;
  logic [1:0] st, nxt;
  always @(posedge clk) begin
    if (!rst_n) st <= S0; else st <= nxt;
  end
  always @(*) begin
    nxt = st;
    case (st)
      S0: nxt = ui_in[0] ? S1 : S0;
      S1: nxt = ui_in[0] ? S2 : S0;
      S2: nxt = ui_in[0] ? S3 : S0;
      S3: nxt = S0;
      default: nxt = S0;
    endcase
  end
  assign uo_out = {6'd0, st};
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ui_in[7:1], uio_in, ena};
endmodule
