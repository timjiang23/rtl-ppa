set sta_continue_on_error 0

proc sky130_report_start {name} {
    puts "SKY130_FLOW_BEGIN_${name}"
}

proc sky130_report_end {name} {
    puts "SKY130_FLOW_END_${name}"
}

if {[catch {
    set power_only $::env(SKY130_FLOW_POWER_ONLY)
    set kind $::env(SKY130_FLOW_ACTIVITY_KIND)
    for {set index 0} {$index < $::env(SKY130_FLOW_LIB_COUNT)} {incr index} {
        read_liberty $::env(SKY130_FLOW_LIB_$index)
    }
    read_verilog $::env(SKY130_FLOW_NETLIST)
    set top $::env(SKY130_FLOW_TOP)
    if {![link_design -no_black_boxes $top]} {
        error "failed to link top $top"
    }
    read_sdc $::env(SKY130_FLOW_SDC)
    if {$::env(SKY130_FLOW_SPEF) ne ""} {
        read_spef $::env(SKY130_FLOW_SPEF)
    }

    report_units
    if {$power_only} {
        if {$::env(SKY130_FLOW_SPEF) eq ""} {
            puts "Power estimate without SPEF interconnect parasitics."
        } else {
            sky130_report_start PARASITICS
            report_parasitic_annotation
            sky130_report_end PARASITICS
        }
    } else {
        check_setup -verbose
        foreach delay {max min} {
            puts "=== $delay timing ==="
            report_checks -path_delay $delay -group_path_count 5 -format full_clock_expanded
            report_worst_slack -$delay
            report_wns -$delay
            report_tns -$delay
        }
    }

    if {$::env(SKY130_FLOW_POWER)} {
        if {$kind ne ""} {
            set reader "read_$kind"
            if {$power_only} { sky130_report_start ACTIVITY }
            $reader -scope $::env(SKY130_FLOW_SCOPE) $::env(SKY130_FLOW_ACTIVITY)
            report_activity_annotation
            if {$power_only} { sky130_report_end ACTIVITY }
        } else {
            puts "=== Power using default activity ==="
        }
        if {$power_only} { sky130_report_start POWER }
        report_power
        if {$power_only} { sky130_report_end POWER }
    }
    puts "SKY130_FLOW_STA_COMPLETE"
} message]} {
    puts stderr "OpenSTA batch failed: $message"
    exit 1
}
