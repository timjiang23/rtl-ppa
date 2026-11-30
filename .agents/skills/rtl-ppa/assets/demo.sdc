# Illustrative interface budgets for demo.v.
set_cmd_units -time ns -capacitance pF
create_clock -name core_clk -period 10.0 [get_ports clk]
set_input_delay -clock core_clk -max 2.0 [get_ports {a b}]
set_input_delay -clock core_clk -min 0.25 [get_ports {a b}]
set_output_delay -clock core_clk -max 2.0 [get_ports q]
set_output_delay -clock core_clk -min 0.25 [get_ports q]
set_input_transition 0.10 [get_ports {a b}]
set_load 0.03 [get_ports q]
