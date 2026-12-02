set_cmd_units -time ps -capacitance fF
create_clock -name core_clk -period 1000 [get_ports clk]
set inputs [get_ports {a b c rst en}]
set_input_delay -clock core_clk -max 50 $inputs
set_input_delay -clock core_clk -min 20 $inputs
set_input_transition 20 $inputs
set outputs [get_ports {q_en* q_sync* q_neg*}]
set_output_delay -clock core_clk -max 50 $outputs
set_output_delay -clock core_clk -min 10 $outputs
set_load 3 $outputs
