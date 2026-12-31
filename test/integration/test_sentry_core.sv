`timescale 1ns / 1ps

module test_sentry_core #(
    parameter bit FULL = 0
);

  localparam int SAMPLE_SIZE = 64;

  logic clk = 1'b0;
  logic reset_n = 1'b0;
  always #5 clk = ~clk;

  logic event_valid = 1'b0;
  logic [3:0] opcode = '0;
  logic [31:0] lba = '0;
  logic [15:0] block_count = '0;
  logic [15:0] time_delta = '0;
  logic [SAMPLE_SIZE-1:0] data_sample = '0;

  logic prediction_valid;
  logic prediction;
  logic block_request;

  sentry_core #(
      .FULL(FULL),
      .SAMPLE_SIZE(SAMPLE_SIZE)
  ) dut (
      .clk(clk),
      .reset_n(reset_n),
      .event_valid(event_valid),
      .opcode(opcode),
      .lba(lba),
      .block_count(block_count),
      .time_delta(time_delta),
      .data_sample(data_sample),
      .prediction_valid(prediction_valid),
      .prediction(prediction),
      .block_request(block_request)
  );

  initial begin
    repeat (2) @(negedge clk);
    reset_n = 1'b1;

    // TODO: Drive decoded events and compare each window with the Python reference.
    $display("sentry_core (FULL=%0b) reset only. No test cases yet.", FULL);
    $finish;
  end

endmodule
