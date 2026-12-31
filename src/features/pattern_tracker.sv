`include "types.sv"

module pattern_tracker (
    input clk,
    input reset_n,
    input event_en,
    input logic [3:0] opcode,
    input window_end,
    input window_reset,

    output logic event_ready,
    output logic feature_valid,
    output logic [7:0] read_write_transition_count,
    output logic [7:0] max_consecutive_writes
);

  logic [3:0] prevOpcode;
  logic [7:0] consecutive_writes;

  always @(posedge clk) begin
    if (~reset_n) begin
      prevOpcode <= opcode_t::OP_OTHER;
      consecutive_writes <= 8'b0;
      event_ready <= 1'b1;
      feature_valid <= 1'b0;
      read_write_transition_count <= 8'b0;
      max_consecutive_writes <= 8'b0;
    end else if (event_en & ~window_end & event_ready) begin
      if (opcode == opcode_t::OP_READ) begin
        consecutive_writes <= 8'b0;
        if (prevOpcode == opcode_t::OP_WRITE) // if prev is write, add 1 to counter
          read_write_transition_count <= read_write_transition_count + 1'b1;
      end else if (opcode == opcode_t::OP_WRITE) begin
        consecutive_writes <= consecutive_writes + 1'b1;
        if (prevOpcode == opcode_t::OP_READ) // if prev is read, add 1 to counter
          read_write_transition_count <= read_write_transition_count + 1'b1;
        if (consecutive_writes >= max_consecutive_writes)
          max_consecutive_writes <= consecutive_writes + 1'b1;
      end else begin // other
        consecutive_writes <= 8'b0;
      end
      prevOpcode <= opcode;
    end else if (window_end) begin
      event_ready   <= 1'b0;
      feature_valid <= 1'b1;
    end else if (window_reset) begin
      prevOpcode <= opcode_t::OP_OTHER;
      consecutive_writes <= 8'b0;
      event_ready <= 1'b1;
      feature_valid <= 1'b0;
      read_write_transition_count <= 8'b0;
      max_consecutive_writes <= 8'b0;
    end
  end


endmodule
