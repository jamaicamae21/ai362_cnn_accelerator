# Runs before synth_design (STEPS.SYNTH_DESIGN.TCL.PRE). Tcl only.
# The board's accel_top loads the scratchpads through six write ports on feeder_mp; stop with a
# clear message if the student's feeder_mp lacks any of them.
set need {i_feat_wen i_feat_waddr i_feat_wdata i_filt_wen i_filt_waddr i_filt_wdata}
# The synth run reads the sources into an in-memory design, so get_files can be empty here; the
# run's own script (xem7320_top.tcl in the run folder) lists every source it reads.
set fm {}
foreach f [get_files -quiet *.sv] { lappend fm $f }
if {![llength $fm] && [file exists xem7320_top.tcl]} {
    set fh [open xem7320_top.tcl r]
    set run [read $fh]
    close $fh
    foreach p [regexp -all -inline {[^\s{}]+\.sv} $run] { lappend fm $p }
}
set fm [lsearch -all -inline -nocase -glob $fm */feeder_mp.sv]
if {[llength $fm] != 1} {
    error "synth_pre: expected exactly one feeder_mp.sv among the project sources, found [llength $fm]."
}
set fh [open [lindex $fm 0] r]
set txt [read $fh]
close $fh
regsub -all {/\*.*?\*/} $txt {} txt
regsub -all {//[^\n]*} $txt {} txt
set missing {}
foreach p $need {
    if {![regexp -- "(^|\[^A-Za-z0-9_\])${p}(\$|\[^A-Za-z0-9_\])" $txt]} { lappend missing $p }
}
if {[llength $missing]} {
    puts "ERROR: \[AI362\] feeder_mp.sv ([lindex $fm 0]) is missing port(s): [join $missing {, }]. The board's accel_top loads the scratchpads through i_feat_wen/waddr/wdata and i_filt_wen/waddr/wdata on feeder_mp; add them (see handout: \"Board bring-up, scratchpad write ports\")."
    error "AI362 synth_pre: feeder_mp is missing [join $missing {, }]"
}
puts "synth_pre: feeder_mp has all 6 scratchpad write ports"
