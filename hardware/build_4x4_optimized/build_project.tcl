# Opens AI362_board (made by make_project.tcl) and builds it.
#   vivado -mode batch -source build_project.tcl -tclargs [synth]
# Default: synth_1, impl_1 to write_bitstream, reports + build/xem7320_top.bit in build/.
# "synth": synth_1 only.
set here [file dirname [file normalize [info script]]]
set out  $here/build
file mkdir $out
open_project $here/AI362_board/AI362_board.xpr
set jobs 4
reset_run synth_1
launch_runs synth_1 -jobs $jobs
wait_on_run synth_1
if {[get_property STATUS [get_runs synth_1]] ne "synth_design Complete!"} {
    error "synth_1 failed: [get_property STATUS [get_runs synth_1]]"
}
if {[lindex $argv 0] eq "synth"} { puts "build_project: synth only, done"; return }
open_run synth_1
report_utilization -file $out/util_synth.rpt
close_design
reset_run impl_1
launch_runs impl_1 -to_step write_bitstream -jobs $jobs
wait_on_run impl_1
if {![string match "*write_bitstream Complete*" [get_property STATUS [get_runs impl_1]]]} {
    error "impl_1 failed: [get_property STATUS [get_runs impl_1]]"
}
open_run impl_1
report_route_status                  -file $out/route_status.rpt
report_utilization                   -file $out/util.rpt
report_utilization -hierarchical     -file $out/util_hier.rpt
report_timing_summary                -file $out/timing_summary.rpt
report_timing -max_paths 5 -nworst 1 -file $out/timing_paths.rpt
report_cdc                           -file $out/cdc.rpt
report_cdc -details                  -file $out/cdc_details.rpt
report_clock_interaction             -file $out/clock_interaction.rpt
file copy -force $here/AI362_board/AI362_board.runs/impl_1/xem7320_top.bit $out/xem7320_top.bit
puts "build_project: OK"
