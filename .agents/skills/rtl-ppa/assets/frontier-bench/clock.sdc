set_cmd_units -time ps -capacitance fF
create_clock -name core -period 1000 [get_ports clk]
set data_inputs [get_ports -filter {direction == input} *]
set data_inputs [lsearch -all -inline -not -exact $data_inputs [get_ports clk]]
set_input_delay -clock core -min 80 $data_inputs
set_input_delay -clock core -max 120 $data_inputs
set_output_delay -clock core -min 0 [all_outputs]
set_output_delay -clock core -max 100 [all_outputs]
set_input_transition 20 $data_inputs
set_load 3 [all_outputs]
