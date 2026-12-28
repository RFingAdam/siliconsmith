// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: Apache-2.0

// 115200 baud 8N1 UART for a Tiny Tapeout 1x1 tile.
// TX on uo_out[4], RX on ui_in[3] (demo-board UART-to-USB pins).
// ui_in[2] at reset selects the clock: 0 = 50 MHz (434 cycles/bit), 1 = 10 MHz (87).

`default_nettype none

module uart (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  localparam [8:0] CLKS_50MHZ = 9'd434;
  localparam [8:0] CLKS_10MHZ = 9'd87;

  wire       tx_we = ui_in[0];
  wire       nibble_sel = ui_in[1];
  wire       clock_sel = ui_in[2];
  wire       uart_rx = ui_in[3];
  wire [7:0] tx_data = uio_in;

  reg [8:0] clks_per_bit;

  // -- TX: shift start, 8 data bits (LSB first), stop. ---------------------------------------

  reg        tx_busy;
  reg        uart_tx;
  reg [9:0]  tx_shift;
  reg [3:0]  tx_bits;
  reg [8:0]  tx_clk;

  // -- RX: sample mid-bit after a valid start bit. -------------------------------------------

  localparam [1:0] RX_IDLE = 2'd0;
  localparam [1:0] RX_START = 2'd1;
  localparam [1:0] RX_DATA = 2'd2;
  localparam [1:0] RX_STOP = 2'd3;

  reg [1:0] rx_state;
  reg [7:0] rx_data;
  reg [7:0] rx_shift;
  reg [3:0] rx_bits;
  reg [8:0] rx_clk;
  reg       rx_valid;
  reg       rx_err;

  always @(posedge clk) begin
    if (!rst_n) begin
      clks_per_bit <= clock_sel ? CLKS_10MHZ : CLKS_50MHZ;
      tx_busy <= 1'b0;
      uart_tx <= 1'b1;
      tx_shift <= 10'h3FF;
      tx_bits <= 4'd0;
      tx_clk <= 9'd0;
      rx_state <= RX_IDLE;
      rx_data <= 8'd0;
      rx_shift <= 8'd0;
      rx_bits <= 4'd0;
      rx_clk <= 9'd0;
      rx_valid <= 1'b0;
      rx_err <= 1'b0;
    end else begin
      if (!tx_busy) begin
        if (tx_we) begin
          tx_shift <= {1'b1, tx_data, 1'b0};
          uart_tx <= 1'b0;
          tx_busy <= 1'b1;
          tx_bits <= 4'd9;
          tx_clk <= 9'd0;
        end
      end else if (tx_clk == clks_per_bit - 9'd1) begin
        tx_clk <= 9'd0;
        tx_shift <= {1'b1, tx_shift[9:1]};
        uart_tx <= tx_shift[1];
        if (tx_bits == 4'd0) tx_busy <= 1'b0;
        else tx_bits <= tx_bits - 4'd1;
      end else begin
        tx_clk <= tx_clk + 9'd1;
      end

      case (rx_state)
        RX_IDLE: begin
          rx_clk <= 9'd0;
          if (uart_rx == 1'b0) rx_state <= RX_START;
        end
        RX_START: begin
          if (rx_clk == {1'b0, clks_per_bit[8:1]} - 9'd1) begin
            rx_clk <= 9'd0;
            if (uart_rx == 1'b0) begin
              rx_state <= RX_DATA;
              rx_bits <= 4'd0;
              rx_valid <= 1'b0;
              rx_err <= 1'b0;
            end else rx_state <= RX_IDLE;
          end else rx_clk <= rx_clk + 9'd1;
        end
        RX_DATA: begin
          if (rx_clk == clks_per_bit - 9'd1) begin
            rx_clk <= 9'd0;
            rx_shift <= {uart_rx, rx_shift[7:1]};
            if (rx_bits == 4'd7) rx_state <= RX_STOP;
            else rx_bits <= rx_bits + 4'd1;
          end else rx_clk <= rx_clk + 9'd1;
        end
        default: begin
          if (rx_clk == clks_per_bit - 9'd1) begin
            rx_clk <= 9'd0;
            rx_state <= RX_IDLE;
            if (uart_rx == 1'b1) begin
              rx_data <= rx_shift;
              rx_valid <= 1'b1;
            end else rx_err <= 1'b1;
          end else rx_clk <= rx_clk + 9'd1;
        end
      endcase
    end
  end

  assign uo_out[3:0] = nibble_sel ? rx_data[7:4] : rx_data[3:0];
  assign uo_out[4] = uart_tx;
  assign uo_out[5] = rx_valid;
  assign uo_out[6] = tx_busy;
  assign uo_out[7] = rx_err;
  assign uio_out = 8'd0;
  assign uio_oe = 8'd0;

  wire _unused = &{ena, ui_in[7:4], 1'b0};

endmodule
