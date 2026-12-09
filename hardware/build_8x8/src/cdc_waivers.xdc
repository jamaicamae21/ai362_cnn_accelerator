## CDC waivers: clk_acc <-> ui_clk (clk_pll_i) through mem_mig's two async FIFOs ##
#
# Every unsafe (CDC-13) and unknown (CDC-1) clk_acc <-> ui_clk endpoint report_cdc found (build of
# 2026-10-26: 435 + 43) starts at the storage of an async_fifo: u_req_fifo/mem (written on
# clk_acc, read on ui_clk) or u_rsp_fifo/mem (written on ui_clk, read on clk_acc). That storage is
# LUTRAM, so its read is combinational (first-word-fall-through) and report_cdc sees an
# asynchronous source driving logic (the MIG's app_* registers, the tag LUTRAM, host_if's FIFO and
# scratchpads) with no synchronizer. It needs none: a word is read only after its write-pointer
# step has crossed the Gray-pointer synchronizer (two ASYNC_REG flops), so it has been stable for
# at least two read-clock edges (see async_fifo.sv). The XDC's set_max_delay -datapath_only 10.000
# still bounds these paths. The Gray-pointer synchronizers themselves report as CDC-3/CDC-6 (safe)
# and are not waived. Patterns match the storage's pins by hierarchy, so they survive renaming of
# the LUTRAM primitives (mem_reg_0_15_0_5, ...) when a FIFO's depth or width changes.

create_waiver -type CDC -id {CDC-13} -from [get_pins -hier -filter {NAME =~ */u_req_fifo/mem_reg*/CLK}] -description {async_fifo storage (LUTRAM, written on clk_acc) read on ui_clk only after the Gray write pointer is synchronized}
create_waiver -type CDC -id {CDC-1} -from [get_pins -hier -filter {NAME =~ */u_req_fifo/mem_reg*/CLK}] -description {async_fifo storage (LUTRAM, written on clk_acc) read on ui_clk only after the Gray write pointer is synchronized}
create_waiver -type CDC -id {CDC-13} -from [get_pins -hier -filter {NAME =~ */u_rsp_fifo/mem_reg*/CLK}] -description {async_fifo storage (LUTRAM, written on ui_clk) read on clk_acc only after the Gray write pointer is synchronized}
create_waiver -type CDC -id {CDC-1} -from [get_pins -hier -filter {NAME =~ */u_rsp_fifo/mem_reg*/CLK}] -description {async_fifo storage (LUTRAM, written on ui_clk) read on clk_acc only after the Gray write pointer is synchronized}
