/*
* Copyright (c) 2024 Your Name
* SPDX-License-Identifier: Apache-2.0
*/

`default_nettype none

// Tinytapeout interface for the project
module tt_um_sentry (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  localparam int SAMPLE_SIZE = 64;

  wire event_valid;
  wire [3:0] opcode;
  wire [31:0] lba;
  wire [15:0] block_count;
  wire [15:0] time_delta;
  wire [SAMPLE_SIZE - 1:0] data_sample;

  input_receiver #(
      .SAMPLE_SIZE(SAMPLE_SIZE)
  ) receiver (
      .clk(clk),
      .reset_n(rst_n),
      .data_in({uio_in, ui_in}),
      .event_valid(event_valid),
      .opcode(opcode),
      .lba(lba),
      .block_count(block_count),
      .time_delta(time_delta),
      .data_sample(data_sample)
  );

  sentry_core #(
      .FULL(1'b0),
      .SAMPLE_SIZE(SAMPLE_SIZE)
  ) core (
      .clk(clk),
      .reset_n(rst_n),
      .event_valid(event_valid),
      .opcode(opcode),
      .lba(lba),
      .block_count(block_count),
      .time_delta(time_delta),
      .data_sample(data_sample),
      .prediction(uo_out[0]),
      .prediction_valid(uo_out[1]),
      .block_request(uo_out[2])
  );

  assign uo_out[7:3] = 0;
  assign uio_out = 0;
  assign uio_oe  = 0;

  // List all unused inputs to prevent warnings
  wire _unused = &{ena, 1'b0};

endmodule
