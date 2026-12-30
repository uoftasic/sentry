`ifndef OPCODE_TYPES
`define OPCODE_TYPES

/* verilator lint_off DECLFILENAME */
package opcode_t;
/* verilator lint_on DECLFILENAME */
  typedef enum logic [3:0] {
    Read = 4'b0000,
    Write = 4'b0001,
    Deallocate = 4'b0010,
    Other = 4'b0011
  } opcode_t;

endpackage

`endif