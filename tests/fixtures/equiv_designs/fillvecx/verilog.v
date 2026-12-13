// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: AGPL-3.0-or-later

// #69 risky neighbour of fillvec: a step of 2 leaves odd bits unwritten, then a read.
// Yosys `check -assert` reports NODRIVER on those bits, so this file is not an integration
// seed: the tree unit test (`test_a_loop_that_fills_a_vector_bit_by_bit_is_written_after`)
// is the neighbour that reaches the guard.
`default_nettype none
module fillvecx (
    input  wire [7:0] ui_in, output wire [7:0] uo_out, input  wire [7:0] uio_in,
    output wire [7:0] uio_out, output wire [7:0] uio_oe, input  wire ena,
    input  wire clk, input  wire rst_n);
  logic [7:0] t, y;
  /* verilator lint_off WIDTHTRUNC */
  always @(*) begin
    for (int i = 0; i < 8; i += 2) t[i] = ui_in[i];
    y = t;
  end
  /* verilator lint_on WIDTHTRUNC */
  assign uo_out = y;
  assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, uio_in, ena, clk, rst_n};
endmodule
