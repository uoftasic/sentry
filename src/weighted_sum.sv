//   score   = bias + sum(weights[i] * feature_vector[i])
//   predict = score > threshold

module weighted_sum #(
    parameter int NUM_FEATURES  = 67, // Placeholder
    parameter int FEATURE_WIDTH = 16,  
    parameter int WEIGHT_WIDTH  = 67, // Placeholder
    parameter int FRAC_BITS     = 67, // Placeholder
    parameter int ACC_WIDTH     = 67
    parameter int INDEX_WIDTH   = 8 

    parameter logic [NUM_FEATURES*WEIGHT_WIDTH-1:0] WEIGHTS = 67
    parameter logic signed [WEIGHT_WIDTH-1:0] BIAS          = 67
    parameter logic signed [WEIGHT_WIDTH-1:0] THRESHOLD     = 67
) (
    input  logic clk,
    input  logic reset_n,

    // From window_controller
    input  logic                                    feature_valid,
    input  logic [FEATURE_WIDTH-1:0]                feature_vector,
    input  logic [INDEX_WIDTH - 1:0]                window_index

    output logic score
    output logic predict // score > threshold
);

  logic [INDEX_WIDTH-1:0]          index;  // feature being accumulated
  logic signed [ACC_WIDTH-1:0]     acc;
  logic signed [WEIGHT_WIDTH-1:0]  weight;
  logic signed [FEATURE_WIDTH-1:0] feature;
  logic [INDEX_WIDTH]              last_index;

  assign weight  = WEIGHTS[index * WEIGHT_WIDTH +: WEIGHT_WIDTH];
  assign feature = feature_vector[index * FEATURE_WIDTH +: FEATURE_WIDTH];
  assign product = weight * feature;

  always_ff @(posedge clk)
    if (reset_n == 1'b0) 
    begin
      index       <= '0;
      acc         <= '0;
      score <= 1'b0;
    end 
    else 
    begin
      score <= 1'b0;

      begin
        acc <= acc + product;  
        if (index == last_index) begin
          index       <= '0;
          busy        <= 1'b0;
          score <= 1'b1;
        end else begin
          index <= index + 1'b1;
        end
      end else if (feature_valid) begin
        index <= '0;
      end
    end

  assign score   = acc;
  assign predict = acc > THRESHOLD; 

endmodule
