`timescale 1ns / 1ps

// Types shared across the accelerator.
package accel_pkg;

    localparam int CFG_FIELD_WIDTH = 16;
    // Fields in layer_cfg_t, so $bits(layer_cfg_t) == CFG_FIELDS * CFG_FIELD_WIDTH. yosys cannot
    // take $bits of a type, so code it parses sizes the config from these two.
    localparam int CFG_FIELDS = 15;

    // What the output stage writes for each accumulator acc of output channel k:
    //   RAW32        acc + bias[k], 32 bits, wrapping
    //   REQUANT      the requantized value, clamped to [-128, 127], sign-extended to 32 bits
    //   REQUANT_RELU the requantized value, clamped to [0, 127]
    // Other values are invalid. A zeroed field means RAW32.
    typedef enum logic [CFG_FIELD_WIDTH-1:0] {
        RAW32        = 0,
        REQUANT      = 1,
        REQUANT_RELU = 2
    } out_mode_e;

    // Runtime layer configuration. Every field is unsigned and
    // CFG_FIELD_WIDTH bits wide. crs, p, q, pq and kpq are precomputed by software so the
    // hardware needs no divider, and the output router no multiplier:
    //   crs = c * r * s
    //   p   = (h + 2*pad - r) / stride + 1
    //   q   = (w + 2*pad - s) / stride + 1
    //   pq  = p * q
    //   kpq = k * p * q
    // A fully-connected layer is h = w = r = s = 1, pad = 0, stride = 1, crs = c.
    // Packed, so it can cross a module port under iverilog.
    typedef struct packed {
        logic [CFG_FIELD_WIDTH-1:0] n;         // batch size
        logic [CFG_FIELD_WIDTH-1:0] c;         // input channels
        logic [CFG_FIELD_WIDTH-1:0] h;         // input height
        logic [CFG_FIELD_WIDTH-1:0] w;         // input width
        logic [CFG_FIELD_WIDTH-1:0] k;         // output channels
        logic [CFG_FIELD_WIDTH-1:0] r;         // kernel height
        logic [CFG_FIELD_WIDTH-1:0] s;         // kernel width
        logic [CFG_FIELD_WIDTH-1:0] pad;       // zero padding, both axes
        logic [CFG_FIELD_WIDTH-1:0] stride;    // stride, both axes
        logic [CFG_FIELD_WIDTH-1:0] crs;       // reduction depth
        logic [CFG_FIELD_WIDTH-1:0] p;         // output height
        logic [CFG_FIELD_WIDTH-1:0] q;         // output width
        logic [CFG_FIELD_WIDTH-1:0] pq;        // output pixels per image
        logic [CFG_FIELD_WIDTH-1:0] kpq;       // output words per image
        out_mode_e                  out_mode;  // output stage: raw or requantized
    } layer_cfg_t;

endpackage
