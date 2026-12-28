// SPDX-FileCopyrightText: 2026 Adam Engelbrecht
// SPDX-License-Identifier: Apache-2.0

// Tiny RV32E subset for a Tiny Tapeout 2x2 tile.
// Built-in program: Fibonacci. ui_in[3:0] is n at reset (0..13 fits in 8 bits).
// Result (fib(n), x10[7:0]) on uo_out; uio_out[0] is 1 when the program has halted.
// Instructions: ADDI, ADD, BEQ, JAL, EBREAK. x0 is hardwired 0. No data memory.

`default_nettype none

module cpu (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  // Word addresses of the built-in program (see the case below).
  //   0: addi x5, x0, 0        a = 0
  //   1: addi x6, x0, 1        b = 1
  //   2: addi x7, x11, 0       n = x11 (latched from ui_in[3:0] at reset)
  //   3: beq  x7, x0, +24      if n == 0 goto 9
  //   4: add  x8, x5, x6       tmp = a + b
  //   5: addi x5, x6, 0        a = b
  //   6: addi x6, x8, 0        b = tmp
  //   7: addi x7, x7, -1       n = n - 1
  //   8: jal  x0, -20          goto 3
  //   9: addi x10, x5, 0       result = a
  //  10: ebreak                halt

  reg [5:0]  pc;
  reg        halted;
  reg [7:0]  result;
  reg [31:0] rf [0:15];

  reg [31:0] inst;

  always @(*) begin
    case (pc[5:2])
      4'd0:  inst = 32'h00000293;
      4'd1:  inst = 32'h00100313;
      4'd2:  inst = 32'h00058393;
      4'd3:  inst = 32'h00038C63;
      4'd4:  inst = 32'h00628433;
      4'd5:  inst = 32'h00030293;
      4'd6:  inst = 32'h00040313;
      4'd7:  inst = 32'hFFF38393;
      4'd8:  inst = 32'hFEDFF06F;
      4'd9:  inst = 32'h00028513;
      default: inst = 32'h00100073;
    endcase
  end

  wire [6:0] opcode = inst[6:0];
  wire [4:0] rd     = inst[11:7];
  wire [2:0] funct3 = inst[14:12];
  wire [4:0] rs1    = inst[19:15];
  wire [4:0] rs2    = inst[24:20];
  wire [6:0] funct7 = inst[31:25];

  wire is_addi   = (opcode == 7'b0010011) && (funct3 == 3'b000);
  wire is_add    = (opcode == 7'b0110011) && (funct3 == 3'b000) && (funct7 == 7'b0000000);
  wire is_beq    = (opcode == 7'b1100011) && (funct3 == 3'b000);
  wire is_jal    = (opcode == 7'b1101111);
  wire is_ebreak = (inst == 32'h00100073);

  wire [31:0] i_imm = {{20{inst[31]}}, inst[31:20]};
  wire [31:0] b_imm = {{19{inst[31]}}, inst[31], inst[7], inst[30:25], inst[11:8], 1'b0};
  wire [31:0] j_imm = {{11{inst[31]}}, inst[31], inst[19:12], inst[20], inst[30:21], 1'b0};

  wire [3:0] rs1_a = rs1[4] ? 4'd0 : rs1[3:0];
  wire [3:0] rs2_a = rs2[4] ? 4'd0 : rs2[3:0];
  wire [3:0] rd_a  = rd[4]  ? 4'd0 : rd[3:0];

  wire [31:0] rs1_val = rf[rs1_a];
  wire [31:0] rs2_val = rf[rs2_a];

  wire [31:0] pc_ext   = {26'd0, pc};
  wire [31:0] pc_plus4 = pc_ext + 32'd4;
  wire [31:0] alu_add  = rs1_val + (is_addi ? i_imm : rs2_val);
  wire [31:0] wd       = is_jal ? pc_plus4 : alu_add;
  wire        take_beq = is_beq && (rs1_val == rs2_val);
  wire [31:0] next_pc32 = is_jal ? (pc_ext + j_imm) : (take_beq ? (pc_ext + b_imm) : pc_plus4);
  wire        rf_we = (rd != 5'd0) && (is_addi || is_add || is_jal);

  integer i;

  always @(posedge clk) begin
    if (!rst_n) begin
      pc      <= 6'd0;
      halted  <= 1'b0;
      result  <= 8'd0;
      for (i = 0; i < 16; i = i + 1) begin
        rf[i] <= (i == 11) ? {28'd0, ui_in[3:0]} : 32'd0;
      end
    end else if (!halted) begin
      if (is_ebreak) begin
        halted <= 1'b1;
      end else begin
        pc <= next_pc32[5:0];
        if (rf_we) begin
          rf[rd_a] <= wd;
          if (rd == 5'd10) result <= wd[7:0];
        end
      end
    end
  end

  assign uo_out  = result;
  assign uio_out = {7'd0, halted};
  assign uio_oe  = 8'b0000_0001;

  wire _unused = &{ena, ui_in[7:4], uio_in, next_pc32[31:6], wd[31:8], pc[1:0], 1'b0};

endmodule
