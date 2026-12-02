set sta_continue_on_error 0

proc rtl_ppa_report_start {name} {
    puts "RTL_PPA_FLOW_BEGIN_${name}"
}

proc rtl_ppa_report_end {name} {
    puts "RTL_PPA_FLOW_END_${name}"
}

if {[catch {
    set power_only $::env(RTL_PPA_FLOW_POWER_ONLY)
    set kind $::env(RTL_PPA_FLOW_ACTIVITY_KIND)
    for {set index 0} {$index < $::env(RTL_PPA_FLOW_LIB_COUNT)} {incr index} {
        read_liberty $::env(RTL_PPA_FLOW_LIB_$index)
    }
    read_verilog $::env(RTL_PPA_FLOW_NETLIST)
    set top $::env(RTL_PPA_FLOW_TOP)
    if {![link_design -no_black_boxes $top]} {
        error "failed to link top $top"
    }
    read_sdc $::env(RTL_PPA_FLOW_SDC)
    if {$::env(RTL_PPA_FLOW_SPEF) ne ""} {
        read_spef $::env(RTL_PPA_FLOW_SPEF)
    }

    report_units
    if {$power_only} {
        if {$::env(RTL_PPA_FLOW_SPEF) eq ""} {
            puts "Power estimate without SPEF interconnect parasitics."
        } else {
            rtl_ppa_report_start PARASITICS
            report_parasitic_annotation
            rtl_ppa_report_end PARASITICS
        }
    } else {
        puts "RTL_PPA_FLOW_CHECK_SETUP [check_setup -verbose]"
        set path_options {-path_delay max -sort_by_slack -group_path_count 1 -format json}
        set path_dir $::env(RTL_PPA_FLOW_REPORT_DIR)
        report_checks {*}$path_options > [file join $path_dir critical-path.json]
        set launches [all_registers -edge_triggered -clock_pins]
        set captures [all_registers -edge_triggered -data_pins]
        if {[llength $launches] && [llength $captures]} {
            report_checks {*}$path_options -from $launches -to $captures > [file join $path_dir reg-path.json]
        }
        foreach delay {max min} {
            puts "=== $delay timing ==="
            report_checks -path_delay $delay -sort_by_slack -group_path_count 5 -format full_clock_expanded
            report_worst_slack -$delay
            report_wns -$delay
            report_tns -$delay
        }
    }

    if {$::env(RTL_PPA_FLOW_POWER)} {
        if {$kind ne ""} {
            set reader "read_$kind"
            if {$power_only} { rtl_ppa_report_start ACTIVITY }
            $reader -scope $::env(RTL_PPA_FLOW_SCOPE) $::env(RTL_PPA_FLOW_ACTIVITY)
            report_activity_annotation
            if {$power_only} { rtl_ppa_report_end ACTIVITY }
        } else {
            puts "=== Power using default activity ==="
        }
        if {$power_only} { rtl_ppa_report_start POWER }
        report_power
        if {$power_only} { rtl_ppa_report_end POWER }
    }
    puts "RTL_PPA_FLOW_STA_COMPLETE"
} message]} {
    puts stderr "OpenSTA batch failed: $message"
    exit 1
}
