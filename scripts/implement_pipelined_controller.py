from pathlib import Path

# Modify only the hardware-optimized version H.
ROOT = Path("hardware/build_4x4_optimized/src")

ctrl_path = ROOT / "accel/accel_ctrl.sv"
top_path = ROOT / "accel_top.sv"

ctrl = ctrl_path.read_text()
top = top_path.read_text()

# Prevent accidental repeated patching.
if "o_rt_pix_first" in ctrl:
    raise RuntimeError("Controller is already modified.")

# Add independent output-router tile strobes.
ctrl = ctrl.replace(
    "    output logic o_rewind,",
    """    output logic o_rewind,

    output logic o_rt_pix_first,
    output logic o_rt_pix_next,
    output logic o_rt_ch_first,
    output logic o_rt_ch_next,"""
)

# Replace the original controller scheduling logic.
start = ctrl.index("    typedef enum logic")
end = ctrl.index("    // The controller needs only")

new_logic = """
    // Compute FSM and independent output-drain scheduler.
    typedef enum logic [2:0] {
        S_IDLE,
        S_STROBE,
        S_FEED,
        S_WAIT,
        S_LOAD_CLR,
        S_FINISH,
        S_DONE
    } state_e;

    state_e state;

    logic reg_new_ch;
    logic reg_first;

    logic [FW-1:0] reg_k0;
    logic [CW-1:0] reg_cyc;

    // Independent drain metadata.
    logic drain_active;
    logic [FW-1:0] drain_k0;
    logic [FW-1:0] reg_d;
    logic [GW-1:0] reg_g;

    logic pending_router;
    logic pending_new_ch;

    logic [CW-1:0] feed_last;
    logic grp_last;
    logic ch_last;
    logic drain_last;

    assign feed_last = cfg_crs + ROWS + COLS;
    assign grp_last = (reg_g == GROUPS - 1);

    assign ch_last =
        ({1'b0, reg_k0} + COLS >= {1'b0, cfg_k});

    assign drain_last =
        drain_active &&
        grp_last &&
        (reg_d == COLS - 1);

    always_ff @(posedge clk) begin
        if (!nrst) begin
            state           <= S_IDLE;
            reg_new_ch      <= 1'b0;
            reg_first       <= 1'b0;
            reg_k0          <= '0;
            reg_cyc         <= '0;
            drain_active    <= 1'b0;
            drain_k0        <= '0;
            reg_d           <= '0;
            reg_g           <= '0;
            pending_router  <= 1'b0;
            pending_new_ch  <= 1'b0;
        end else begin

            // Drain the previous tile independently
            // while the next tile is being computed.
            if (drain_active) begin
                if (grp_last) begin
                    reg_g <= '0;

                    if (reg_d == COLS - 1) begin
                        reg_d <= '0;
                        drain_active <= 1'b0;
                    end else begin
                        reg_d <= reg_d + 1'b1;
                    end
                end else begin
                    reg_g <= reg_g + 1'b1;
                end
            end

            // Advance router metadata only after the
            // previous tile has finished draining.
            if (pending_router && !drain_active)
                pending_router <= 1'b0;

            case (state)
                S_IDLE: begin
                    if (i_start) begin
                        state      <= S_STROBE;
                        reg_new_ch <= 1'b1;
                        reg_first  <= 1'b1;
                        reg_k0     <= '0;
                        reg_cyc    <= '0;
                    end
                end

                S_STROBE: begin
                    state      <= S_FEED;
                    reg_new_ch <= 1'b0;
                    reg_first  <= 1'b0;
                    reg_cyc    <= '0;
                end

                S_FEED: begin
                    if (reg_cyc == feed_last) begin
                        reg_cyc <= '0;
                        state   <= S_WAIT;
                    end else begin
                        reg_cyc <= reg_cyc + 1'b1;
                    end
                end

                // Do not overwrite the shift registers
                // until the previous tile has drained.
                S_WAIT: begin
                    if (!drain_active &&
                        !pending_router)
                        state <= S_LOAD_CLR;
                end

                S_LOAD_CLR: begin
                    drain_active <= 1'b1;
                    drain_k0     <= reg_k0;
                    reg_d        <= '0;
                    reg_g        <= '0;

                    if (!i_pix_last) begin
                        state           <= S_STROBE;
                        reg_new_ch      <= 1'b0;
                        pending_router  <= 1'b1;
                        pending_new_ch  <= 1'b0;
                    end else if (!ch_last) begin
                        state           <= S_STROBE;
                        reg_new_ch      <= 1'b1;
                        reg_k0          <= reg_k0 + COLS;
                        pending_router  <= 1'b1;
                        pending_new_ch  <= 1'b1;
                    end else begin
                        state <= S_FINISH;
                    end
                end

                S_FINISH: begin
                    if (!drain_active)
                        state <= S_DONE;
                end

                S_DONE: begin
                    state <= S_IDLE;
                end

                default: begin
                    state <= S_IDLE;
                end
            endcase
        end
    end

    always_comb begin
        o_busy          = (state != S_IDLE);
        o_done          = (state == S_DONE);

        o_pix_first     = 1'b0;
        o_pix_next      = 1'b0;
        o_ch_first      = 1'b0;
        o_ch_next       = 1'b0;
        o_rewind        = 1'b0;

        o_rt_pix_first  = 1'b0;
        o_rt_pix_next   = 1'b0;
        o_rt_ch_first   = 1'b0;
        o_rt_ch_next    = 1'b0;

        o_feat_pop      = '0;
        o_filt_pop      = '0;

        pe_pipeline_en  = 1'b0;
        pe_pipeline_clr = 1'b0;
        pe_accu_clr     = 1'b0;
        pe_shift_load   = 1'b0;
        pe_shift_en     = 1'b0;

        o_drain         = drain_active;
        o_k             = '0;
        o_row_grp       = '0;

        // Independent output drain controls.
        if (drain_active) begin
            o_k       = drain_k0 + COLS - 1 - reg_d;
            o_row_grp = reg_g;

            if (grp_last && (reg_d < COLS - 1))
                pe_shift_en = 1'b1;
        end

        // Deferred router strobe.
        if (pending_router && !drain_active) begin
            if (pending_new_ch) begin
                o_rt_pix_first = 1'b1;
                o_rt_ch_next   = 1'b1;
            end else begin
                o_rt_pix_next = 1'b1;
            end
        end

        case (state)
            S_STROBE: begin
                if (reg_new_ch) begin
                    o_pix_first = 1'b1;

                    if (reg_first) begin
                        o_ch_first     = 1'b1;
                        o_rt_pix_first = 1'b1;
                        o_rt_ch_first  = 1'b1;
                    end else begin
                        o_ch_next = 1'b1;
                    end
                end else begin
                    o_pix_next = 1'b1;
                    o_rewind   = 1'b1;
                end
            end

            S_FEED: begin
                pe_pipeline_en = 1'b1;

                for (int i = 0; i < ROWS; i++) begin
                    if ((reg_cyc >= i) &&
                        (reg_cyc < i + cfg_crs))
                        o_feat_pop[i] = 1'b1;
                end

                for (int j = 0; j < COLS; j++) begin
                    if ((reg_cyc >= j) &&
                        (reg_cyc < j + cfg_crs))
                        o_filt_pop[j] = 1'b1;
                end
            end

            S_LOAD_CLR: begin
                pe_shift_load = 1'b1;
                pe_accu_clr   = 1'b1;
            end

            default: begin
            end
        endcase
    end

"""

ctrl = ctrl[:start] + new_logic + ctrl[end:]

# Declare independent router signals.
top = top.replace(
    "    // Pops, controller -> feeder.",
    """    // Independent output-router tile strobes.
    logic rt_pix_first;
    logic rt_pix_next;
    logic rt_ch_first;
    logic rt_ch_next;

    // Pops, controller -> feeder."""
)

# Connect the controller's new outputs.
top = top.replace(
    "        .o_rewind       (rewind),",
    """        .o_rewind       (rewind),
        .o_rt_pix_first (rt_pix_first),
        .o_rt_pix_next  (rt_pix_next),
        .o_rt_ch_first  (rt_ch_first),
        .o_rt_ch_next   (rt_ch_next),"""
)

# Redirect only the output router's tile strobes.
router_start = top.index(") u_router (")

before = top[:router_start]
router = top[router_start:]

router = router.replace(
    ".i_pix_first(pix_first)",
    ".i_pix_first(rt_pix_first)", 1
)

router = router.replace(
    ".i_pix_next (pix_next)",
    ".i_pix_next (rt_pix_next)", 1
)

router = router.replace(
    ".i_ch_first (ch_first)",
    ".i_ch_first (rt_ch_first)", 1
)

router = router.replace(
    ".i_ch_next  (ch_next)",
    ".i_ch_next  (rt_ch_next)", 1
)

top = before + router

# Validate that the expected connections exist.
for signal in [
    "rt_pix_first",
    "rt_pix_next",
    "rt_ch_first",
    "rt_ch_next"
]:
    assert f".o_{signal}" in top
    assert f"o_{signal}" in ctrl

# Save modified RTL files.
ctrl_path.write_text(ctrl)
top_path.write_text(top)

print("RTL modification completed.")
print("Modified:", ctrl_path)
print("Modified:", top_path)
print("Original version P remains unchanged.")
print("Functional verification is required.")