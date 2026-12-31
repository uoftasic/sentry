`timescale 1ns / 1ps

// Main module for the Sentry project
module sentry_core #(
    parameter bit FULL = 0,  // 0: TinyTapeout, 1: FPGA
    parameter int SAMPLE_SIZE = 64
) (
    input logic clk,
    input logic reset_n,

    input logic event_valid,
    input logic [3:0] opcode,
    input logic [31:0] lba,
    input logic [15:0] block_count,
    input logic [15:0] time_delta,
    input logic [SAMPLE_SIZE - 1:0] data_sample,

    output logic prediction_valid,
    output logic prediction,
    output logic block_request
);

  // TODO: Connect the trackers to window_controller with WINDOW_SIZE = 128.
  // TODO: Feed the window measurements and history to the ANN or Full classifier.
  // TODO: Update the prediction and block request when the classifier finishes.
  assign prediction_valid = 1'b0;
  assign prediction = 1'b0;
  assign block_request = 1'b0;

endmodule
