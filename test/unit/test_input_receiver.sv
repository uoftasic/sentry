`default_nettype none `timescale 1ns / 1ps

module test_input_receiver;

  localparam int CLK_PERIOD_NS = 10;
  localparam int TIMEOUT_CYCLES = 10_000;

  localparam int SAMPLE_SIZE = 64;

  logic clk = 1'b0;
  logic reset_n = 1'b0;  // active low reset

  always #(CLK_PERIOD_NS / 2) clk = ~clk;

  initial begin
    $dumpfile("build/unit/test_input_receiver.fst");
    $dumpvars(0, test_input_receiver);
  end

  logic [15:0] data_in = '0;

  logic event_valid;
  logic [3:0] opcode;
  logic [31:0] lba;
  logic [15:0] block_count;
  logic [15:0] time_delta;
  logic [SAMPLE_SIZE-1:0] data_sample;

  input_receiver #(
      .SAMPLE_SIZE(SAMPLE_SIZE)
  ) dut (
      .clk        (clk),
      .reset_n    (reset_n),
      .data_in    (data_in),
      .event_valid(event_valid),
      .opcode     (opcode),
      .lba        (lba),
      .block_count(block_count),
      .time_delta (time_delta),
      .data_sample(data_sample)
  );

  int error_count = 0;

  task automatic check(input string name, input logic [63:0] actual, input logic [63:0] expected);
    if (actual !== expected) begin
      $error("[%0t] %s: expected 0x%0h, got 0x%0h", $time, name, expected, actual);
      error_count++;
    end
  endtask

  task automatic reset_dut(input int cycles);
    @(negedge clk);
    reset_n = 1'b0;
    repeat (cycles) @(posedge clk);
    @(negedge clk);
    reset_n = 1'b1;
  endtask

  task automatic drive_word(input logic [15:0] word);
    @(negedge clk);
    data_in = word;
    @(posedge clk);
    #1;  // Let nonblocking assignments settle before checks
  endtask

  task automatic idle(input int cycles);
    repeat (cycles) drive_word(16'h0000);
  endtask

  task automatic test_reset_state();
    reset_dut(2);
    check("event_valid", event_valid, 0);
    check("opcode", opcode, 0);
    check("lba", lba, 0);
    check("block_count", block_count, 0);
    check("data_sample", data_sample, 0);
  endtask

  task automatic test_normal_function();
    reset_dut(2);
    drive_word(16'hFF01);  // FF + opcode
    drive_word(16'h1111);  // 1st 16 bits for lba
    drive_word(16'h2222);  // 2nd 16 bits for lba
    drive_word(16'h3333);  // block count
    drive_word(16'h4444);  // 1st 16 bits for sample
    drive_word(16'h5555);  // 2nd 16 bits for sample
    drive_word(16'h6666);  // 3rd 16 bits for sample
    drive_word(16'h7777);  // 4th 16 bits for sample
    drive_word(16'h0000);  // done

    check("event_valid", event_valid, 1);
    check("opcode", opcode, 4'h1);
    check("lba", lba, 32'h1111_2222);
    check("block_count", block_count, 16'h3333);
    check("data_sample", data_sample, 64'h4444_5555_6666_7777);

    idle(1);
    check("event_valid after pulse", event_valid, 0);
  endtask

  initial begin
    test_reset_state();
    $display("Test 1 finished");
    $display("Beginning test 2");
    test_normal_function();
    $display("Test 2 finished");

    if (error_count == 0) begin
      $display("PASS: all checks passed");
      $finish;
    end else begin
      $fatal(1, "FAIL: %0d check(s) failed", error_count);
    end
  end

endmodule
