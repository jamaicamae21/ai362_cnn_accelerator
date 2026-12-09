# Creates the AI362 board Vivado project (Vivado 2026.1, project mode, xc7a75tfgg484-1).
#
#   vivado -mode batch -source make_project.tcl          (or: source make_project.tcl in the Tcl console)
#
# Everything is relative to this script's folder; no drive letters, Tcl file commands only.
# Layout next to this script (build.ps1 stages it from dev/ for the TA; the student zip ships it):
#   src/accel_pkg.sv src/accel_top.sv src/host_if.sv src/async_fifo.sv src/mem_mig.sv
#   src/xem7320_top.sv src/xem7320.xdc                                         (given)
#   ip/mig_a.prj  the DDR3 MIG configuration (fpga/xem7320/mig_upgrade/mkprj.py writes it)
#   accel.txt     student accelerator sources, one path per line, relative to this folder (may be empty)
#   ok_hdl.txt    optional, one line: the FrontPanel HDL directory (default src/ok); its *.v are added
#   synth_pre.tcl checks the feeder_mp scratchpad write ports before synthesis
# Creates AI362_board/ (the project). Does not launch runs: build_project.tcl does (synth, impl,
# bitstream, reports into build/).

set here [file dirname [file normalize [info script]]]
set prj_name AI362_board
set prj_dir  $here/$prj_name

proc read_lines {path} {
    set out {}
    if {![file exists $path]} { return $out }
    set fh [open $path r]
    foreach l [split [read $fh] "\n"] {
        set l [string trim $l]
        if {$l ne ""} { lappend out $l }
    }
    close $fh
    return $out
}

set ok_dirs [read_lines $here/ok_hdl.txt]
if {![llength $ok_dirs]} { set ok_dirs [list $here/src/ok] }
if {[llength $ok_dirs] != 1 || ![file isdirectory [lindex $ok_dirs 0]]} {
    error "FrontPanel HDL directory not found (ok_hdl.txt or src/ok); got '$ok_dirs'"
}
set ok_hdl [lindex $ok_dirs 0]

create_project -force $prj_name $prj_dir -part xc7a75tfgg484-1

set given {}
foreach f {accel_pkg.sv accel_top.sv host_if.sv async_fifo.sv mem_mig.sv xem7320_top.sv} { lappend given $here/src/$f }
foreach f [read_lines $here/accel.txt] { lappend given $here/$f }
add_files -norecurse $given
foreach f [get_files -filter {NAME =~ *.sv}] {
    set_property file_type SystemVerilog $f
}
add_files -norecurse [glob -directory $ok_hdl *.v]
add_files -fileset constrs_1 -norecurse $here/src/xem7320.xdc
# CDC waivers for the clk_acc <-> ui_clk async FIFOs (build.ps1 stages it when present).
if {[file exists $here/src/cdc_waivers.xdc]} {
    add_files -fileset constrs_1 -norecurse $here/src/cdc_waivers.xdc
}
add_files -fileset utils_1 -norecurse $here/synth_pre.tcl

# DDR3 MIG (mig_7series_0), created inside the project from ip/mig_a.prj. The PRJ is copied next
# to the generated .xci and XML_INPUT_FILE points at that copy, so the project folder (and the
# zipped project) carries it and the IP still regenerates after the folder moves.
create_ip -name mig_7series -vendor xilinx.com -library ip -module_name mig_7series_0
set mig [get_ips mig_7series_0]
set mig_dir [file dirname [get_property IP_FILE $mig]]
file copy -force $here/ip/mig_a.prj $mig_dir/mig_a.prj
# The .xci keeps XML_INPUT_FILE as the bare name mig_a.prj; 2026.1's launch_runs fails to generate
# the MIG (IP_Flow 19-167) unless a copy also sits in this folder (chk_gen.py tests it).
file copy -force $here/ip/mig_a.prj $here/mig_a.prj
set_property -dict [list CONFIG.XML_INPUT_FILE $mig_dir/mig_a.prj     CONFIG.RESET_BOARD_INTERFACE {Custom} CONFIG.MIG_DONT_TOUCH_PARAM {Custom}     CONFIG.BOARD_MIG_PARAM {Custom}] $mig
generate_target all $mig

set_property top xem7320_top [current_fileset]
# clk_acc (47.6 MHz) has under 1 ns of slack in feat_addr_gen's address arithmetic, and the MIG
# crowds the placement: run physical optimization after placement and after routing.
set_property STEPS.PHYS_OPT_DESIGN.IS_ENABLED true [get_runs impl_1]
set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED true [get_runs impl_1]
# Incremental compile is not in the free 2026.1 Basic license: with Vivado's default (on), opening
# the project there raises CRITICAL WARNING [Project 96-12].
set_property AUTO_INCREMENTAL_CHECKPOINT 0 [get_runs synth_1]
set_property STEPS.SYNTH_DESIGN.TCL.PRE \
    [get_files -of_objects [get_filesets utils_1] $here/synth_pre.tcl] [get_runs synth_1]
update_compile_order -fileset sources_1
close_project
puts "make_project: created $prj_dir/$prj_name.xpr"
