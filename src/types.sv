`ifndef OPCODE_TYPES
`define OPCODE_TYPES

/* verilator lint_off DECLFILENAME */
package opcode_t;
/* verilator lint_on DECLFILENAME */
  typedef enum logic [3:0] {
    OP_READ = 4'b0000,
    OP_WRITE = 4'b0001,
    OP_DEALLOCATE = 4'b0010,
    OP_OTHER = 4'b0011
  } opcode_t;

endpackage

`endif