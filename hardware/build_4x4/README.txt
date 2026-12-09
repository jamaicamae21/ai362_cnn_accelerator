AI362 board project (XEM7320, Vivado)
=====================================

1. Copy your accelerator .sv files into src/accel/. Copy every .sv of yours except
   accel_top.sv, accel_pkg.sv and your testbenches. Those two files are given in src/.
2. Open AI362_board/AI362_board.xpr in Vivado (File > Project > Open, or double-click it).
3. Flow Navigator > Add Sources > Add or create design sources. Add the files in src/accel/.
   Leave the box "Copy sources into project" unticked. Vivado then uses the files in
   src/accel/, the same files the host tool's sim command reads.
   Your feeder_mp must have the 6 ports i_feat_wen, i_feat_waddr, i_feat_wdata, i_filt_wen,
   i_filt_waddr, i_filt_wdata. Synthesis stops with a message otherwise.
4. Optional: to change the accelerator's size or clock, edit the parameter defaults in
   src/xem7320_top.sv: ROWS, COLS, ADDR_WIDTH, OUT_PORTS, CLK_ACC_DIVIDE. Do not use
   Settings > Generics. The host tool reads the values from the file.
   clk_acc = 1000 MHz / CLK_ACC_DIVIDE. The default 21 gives 47.6 MHz. Keep 10..64.
5. Flow Navigator > Generate Bitstream. The first run also generates and synthesizes the DDR3
   memory controller (MIG). Expected build time: about 11 minutes on a fast PC, roughly
   20-35 minutes on a typical laptop (an estimate). It may stop within the first minute with a
   DDR3 IP error ("Failed to deliver file", IP_Flow 19-...). Then click Generate Bitstream
   again. The failure is intermittent, and a second attempt has passed.
6. Open the implemented design. Type these two commands in the Vivado Tcl console:
     report_timing_summary -file [get_property DIRECTORY [current_project]]/timing.txt
     report_utilization -file [get_property DIRECTORY [current_project]]/utilization.txt
   Both files land in AI362_board/. WNS in timing.txt must be >= 0 ns. Otherwise the
   bitstream may compute wrong results on the board. utilization.txt shows LUT/FF/BRAM/DSP use.

If the project does not open or is damaged: in the Vivado Tcl console, `cd` to this folder and
run `source make_project.tcl`. It recreates AI362_board/. Then repeat steps 3-6.
