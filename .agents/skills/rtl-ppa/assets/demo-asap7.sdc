# Illustrative RVT constraints in ps and fF.
set_cmd_units -time ps -capacitance fF
create_clock -name core_clk -period 250.0 [get_ports clk]
set_input_delay -clock core_clk -max 50.0 [get_ports {a b}]
set_input_delay -clock core_clk -min 20.0 [get_ports {a b}]
set_output_delay -clock core_clk -max 50.0 [get_ports q]
set_output_delay -clock core_clk -min 10.0 [get_ports q]
set_input_transition 20.0 [get_ports {a b}]
set_load 3.0 [get_ports q]
