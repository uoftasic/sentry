module pattern_tracker (
    input clk,
    input reset_n,
    input event_en,
    input logic [3:0] opcode,
    input window_end,
    input window_reset,

    input  logic [31:0] lba,
    input  logic [15:0] block_count,
    input  logic [15:0] time_delta,

    output logic event_ready,
    output logic feature_valid,
    output logic [7:0] read_write_transition_count,
    output logic [7:0] max_consecutive_writes
);


  // ANDREW AND ILIA TELL ME IF THESE ARE THE RIGHT OPCODES!!!!!!!!!
  localparam bit [3:0] read = 4'b000;
  localparam bit [3:0] write = 4'b001;
  localparam bit [3:0] deallocate = 4'b010;
  localparam bit [3:0] other = 4'b011;
  // ANDREW AND ILIA TELL ME IF THESE ARE THE RIGHT OPCODES!!!!!!!!!

  logic [3:0] prevOpcode;
  logic [7:0] consecutive_writes;

  always @(posedge clk) begin
    if (~reset_n) begin
      prevOpcode <= other;
      consecutive_writes <= 8'b0;
      event_ready <= 1'b1;
      feature_valid <= 1'b0;
      read_write_transition_count <= 8'b0;
      max_consecutive_writes <= 8'b0;
    end else if (event_en & ~window_end & event_ready) begin
      if (opcode == read) begin // read branch
        consecutive_writes <= 8'b0;
        if (prevOpcode == write)  //  if prev is write, add 1 to counter
          read_write_transition_count <= read_write_transition_count + 1'b1;
      end else if (opcode == write) begin // write branch
        consecutive_writes <= consecutive_writes + 1'b1;
        if (prevOpcode == read)  // if prev is read, add 1 to counter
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
      prevOpcode <= other;
      consecutive_writes <= 8'b0;
      event_ready <= 1'b1;
      feature_valid <= 1'b0;
      read_write_transition_count <= 8'b0;
      max_consecutive_writes <= 8'b0;
    end
  end


endmodule
