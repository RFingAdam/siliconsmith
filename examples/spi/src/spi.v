// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: Apache-2.0

// SPI slave with an 8-register file for a Tiny Tapeout 1x1 tile.
// ui_in[0] at reset selects the mode: 0 = mode 0 (CPOL=0, CPHA=0), 1 = mode 3 (CPOL=1, CPHA=1).
// A transaction is CS_n low, then 16 bits MSB first: {rw, addr[6:0]} and a data byte.
// rw=1 reads; rw=0 writes. Register 0 is the ID 0xA5 and ignores writes.

`default_nettype none

module spi (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  localparam [7:0] ID = 8'hA5;

  wire cs_n_raw = uio_in[0];
  wire mosi_raw = uio_in[1];
  wire sclk_raw = uio_in[2];
  wire mode3_in = ui_in[0];

  // 2-FF synchronizers plus a previous-value bit so we can see CS and SCLK edges.
  reg [2:0] cs_pipe;
  reg [2:0] mosi_pipe;
  reg [2:0] sclk_pipe;

  wire cs_n = cs_pipe[1];
  wire mosi = mosi_pipe[1];
  wire sclk = sclk_pipe[1];
  wire sclk_prev = sclk_pipe[2];
  wire sclk_rise = sclk & ~sclk_prev;
  wire sclk_fall = ~sclk & sclk_prev;

  reg [7:0] r1;
  reg [7:0] r2;
  reg [7:0] r3;
  reg [7:0] r4;
  reg [7:0] r5;
  reg [7:0] r6;
  reg [7:0] r7;
  reg [7:0] last_data;
  reg [7:0] rx_shift;
  reg [7:0] tx_shift;
  reg [4:0] bit_cnt;
  reg       do_read;
  reg [6:0] cmd_addr;
  reg       miso_q;

  always @(posedge clk) begin
    if (!rst_n) begin
      cs_pipe   <= 3'b111;
      mosi_pipe <= 3'b000;
      sclk_pipe <= {3{mode3_in}};
      r1 <= 8'd0;
      r2 <= 8'd0;
      r3 <= 8'd0;
      r4 <= 8'd0;
      r5 <= 8'd0;
      r6 <= 8'd0;
      r7 <= 8'd0;
      last_data <= 8'd0;
      rx_shift  <= 8'd0;
      tx_shift  <= 8'd0;
      bit_cnt   <= 5'd0;
      do_read   <= 1'b0;
      cmd_addr  <= 7'd0;
      miso_q    <= 1'b0;
    end else begin
      cs_pipe   <= {cs_pipe[1:0], cs_n_raw};
      mosi_pipe <= {mosi_pipe[1:0], mosi_raw};
      sclk_pipe <= {sclk_pipe[1:0], sclk_raw};

      if (cs_n) begin
        bit_cnt  <= 5'd0;
        rx_shift <= 8'd0;
        tx_shift <= 8'd0;
        miso_q   <= 1'b0;
      end else begin
        if (sclk_rise && (bit_cnt < 5'd16)) begin
          rx_shift <= {rx_shift[6:0], mosi};
          if (bit_cnt == 5'd7) begin
            do_read  <= rx_shift[6];
            cmd_addr <= {rx_shift[5:0], mosi};
            case ({rx_shift[5:0], mosi})
              7'd0: begin
                tx_shift  <= ID;
                last_data <= ID;
              end
              7'd1: begin
                tx_shift  <= r1;
                last_data <= r1;
              end
              7'd2: begin
                tx_shift  <= r2;
                last_data <= r2;
              end
              7'd3: begin
                tx_shift  <= r3;
                last_data <= r3;
              end
              7'd4: begin
                tx_shift  <= r4;
                last_data <= r4;
              end
              7'd5: begin
                tx_shift  <= r5;
                last_data <= r5;
              end
              7'd6: begin
                tx_shift  <= r6;
                last_data <= r6;
              end
              7'd7: begin
                tx_shift  <= r7;
                last_data <= r7;
              end
              default: begin
                tx_shift  <= 8'd0;
                last_data <= 8'd0;
              end
            endcase
          end
          if (bit_cnt == 5'd15 && !do_read) begin
            last_data <= {rx_shift[6:0], mosi};
            if (cmd_addr[6:3] == 4'd0) begin
              case (cmd_addr[2:0])
                3'd1: r1 <= {rx_shift[6:0], mosi};
                3'd2: r2 <= {rx_shift[6:0], mosi};
                3'd3: r3 <= {rx_shift[6:0], mosi};
                3'd4: r4 <= {rx_shift[6:0], mosi};
                3'd5: r5 <= {rx_shift[6:0], mosi};
                3'd6: r6 <= {rx_shift[6:0], mosi};
                3'd7: r7 <= {rx_shift[6:0], mosi};
                default: ;
              endcase
            end
          end
          bit_cnt <= bit_cnt + 5'd1;
        end
        if (sclk_fall) begin
          miso_q   <= tx_shift[7];
          tx_shift <= {tx_shift[6:0], 1'b0};
        end
      end
    end
  end

  assign uo_out  = last_data;
  assign uio_out = {4'd0, miso_q, 3'd0};
  assign uio_oe  = cs_n ? 8'd0 : 8'b0000_1000;

  wire _unused = &{ena, ui_in[7:1], uio_in[7:3], 1'b0};

endmodule
