set_cmd_units -time ps -capacitance fF
create_clock -name virtual -period 1500
set_input_delay -clock virtual -min 30 [all_inputs]
set_input_delay -clock virtual -max 80 [all_inputs]
set_output_delay -clock virtual -min 0 [all_outputs]
set_output_delay -clock virtual -max 80 [all_outputs]
set_input_transition 20 [all_inputs]
set_load 3 [all_outputs]
