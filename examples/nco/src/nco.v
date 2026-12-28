// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: Apache-2.0

// PWM and NCO/DDS for a Tiny Tapeout 1x1 tile.
// 12-bit phase accumulator += uio_in each clock; quarter-wave sine LUT on uo_out.
// 8-bit PWM: ui_in is the duty, output on uio_out[0] (high for `duty` counts of 256).

`default_nettype none

module nco (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  wire [7:0] duty = ui_in;
  wire [7:0] fcw = uio_in;

  reg [11:0] phase;
  reg [7:0]  pwm_cnt;

  wire [1:0] quad = phase[11:10];
  wire [3:0] raw_idx = phase[9:6];
  wire [3:0] lut_idx = (quad == 2'b01 || quad == 2'b11) ? (4'd15 - raw_idx) : raw_idx;

  // Quarter-wave magnitudes: round(127 * sin(pi/2 * i / 16)) for i = 0..15.
  reg [7:0] mag;
  always @(*) begin
    case (lut_idx)
      4'd0: mag = 8'd0;
      4'd1: mag = 8'd12;
      4'd2: mag = 8'd25;
      4'd3: mag = 8'd37;
      4'd4: mag = 8'd49;
      4'd5: mag = 8'd60;
      4'd6: mag = 8'd71;
      4'd7: mag = 8'd81;
      4'd8: mag = 8'd90;
      4'd9: mag = 8'd98;
      4'd10: mag = 8'd106;
      4'd11: mag = 8'd112;
      4'd12: mag = 8'd117;
      4'd13: mag = 8'd122;
      4'd14: mag = 8'd125;
      4'd15: mag = 8'd126;
      default: mag = 8'd0;
    endcase
  end

  wire [7:0] sine = quad[1] ? (8'd128 - mag) : (8'd128 + mag);
  wire       pwm = (pwm_cnt < duty);

  reg [7:0] sine_q;
  reg       pwm_q;

  always @(posedge clk) begin
    if (!rst_n) begin
      phase   <= 12'd0;
      pwm_cnt <= 8'd0;
      sine_q  <= 8'd128;
      pwm_q   <= 1'b0;
    end else begin
      phase   <= phase + {4'd0, fcw};
      pwm_cnt <= pwm_cnt + 8'd1;
      sine_q  <= sine;
      pwm_q   <= pwm;
    end
  end

  assign uo_out  = sine_q;
  assign uio_out = {7'd0, pwm_q};
  assign uio_oe  = 8'b0000_0001;

  wire _unused = &{ena, 1'b0};

endmodule
