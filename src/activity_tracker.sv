module activity_tracker #(
    parameter logic [3:0] OP_READ  = 4'd0,  // confirm encoding with team
    parameter logic [3:0] OP_WRITE = 4'd1
) (
    input  logic        clk,
    input  logic        reset_n,
    input  logic        event_valid,
    input  logic        window_reset,
    input  logic [3:0]  opcode,
    input  logic [15:0] block_count,
    input  logic [15:0] time_delta,

    output logic [6:0]  num_writes,
    output logic [21:0] blocks_written,
    output logic [21:0] blocks_read,
    output logic [21:0] window_time
);

logic seen_first;

  always_ff @(posedge clk)
    if (!reset_n || window_reset) begin
      num_writes <= '0;
      // 1. clear blocks_written and blocks_read
      blocks_written <= '0;
      blocks_read <= '0;
      window_time <= '0;
      seen_first <= 1'b0;
    end else if (event_valid) begin
      if (opcode == OP_WRITE) begin
        num_writes <= num_writes + 1'b1;
        // 2. add block_count to blocks_written
        blocks_written <= blocks_written + block_count;
      end else if (opcode == OP_READ) begin
        // 3. add block_count to blocks_read
        blocks_read <= block_count + blocks_read;
      end
      // 4. window_time (later)
      if (seen_first) window_time <= window_time + time_delta;
      seen_first <= 1'b1;
    end

endmodule