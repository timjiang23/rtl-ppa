#!/usr/bin/env python3
"""Combinational or bounded single-clock equivalence between original and revised RTL."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from flow import input_file, module_name, positive_int, yosys_path
from toolchain import check_yosys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", required=True, type=module_name)
    parser.add_argument("--gold", action="append", required=True, type=input_file)
    parser.add_argument("--revised", action="append", required=True, type=input_file)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=positive_int, default=300)
    parser.add_argument("--cycles", type=positive_int)
    parser.add_argument("--clock", type=module_name)
    parser.add_argument("--reset", type=module_name, help="active-high synchronous reset at step 1")
    args = parser.parse_args()
    if args.cycles and (args.cycles < 2 or not args.clock or not args.reset or args.clock == args.reset):
        parser.error("--cycles requires at least 2 steps, --clock and a distinct --reset")
    if not args.cycles and (args.clock or args.reset):
        parser.error("--clock and --reset require --cycles")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    script = out / "equivalence.ys"
    prepared = out / "prepare.ys"
    checkpoint = out / "miter.il"
    deadline = time.monotonic() + args.timeout

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise subprocess.TimeoutExpired("yosys equivalence", args.timeout)
        return seconds

    commands = []
    for label, sources in (("gold", args.gold), ("gate", args.revised)):
        commands.extend([
            "read_verilog -sv " + " ".join(map(yosys_path, sources)),
            f"hierarchy -check -top {args.top}", "proc", "flatten", "opt", "memory_map", "opt",
            "dffunmap", f"rename {args.top} {label}", f"design -stash {label}",
        ])
    commands.extend([
        "design -copy-from gold gold", "design -copy-from gate gate",
        "miter -equiv -flatten gold gate comparison", "hierarchy -top comparison",
        "opt_clean", f"write_json {yosys_path(out / 'miter.json')}",
        f"write_rtlil {yosys_path(checkpoint)}",
    ])
    timing = (f"-seq {args.cycles} -set-init-def -prove-skip 1 "
              f"-set in_{args.reset} 0 -set-at 1 in_{args.reset} 1 " if args.cycles else "")
    sat = ("sat -enable_undef -set-def-inputs " + timing + "-prove trigger 0 -show-inputs -show-outputs "
           f"-dump_vcd {yosys_path(out / 'counterexample.vcd')}")
    prepared.write_text("\n".join(commands) + "\n")
    state, reason = "UNKNOWN", "solver did not return a classified result"
    try:
        check_yosys("yosys", remaining(), log=out / "version.log")
        with (out / "prepare.log").open("w") as log:
            preparation = subprocess.run(["yosys", "-s", prepared], stdout=log,
                                         stderr=subprocess.STDOUT, timeout=remaining())
        snapshot = out / "miter.json"
        module = json.loads(snapshot.read_text())["modules"]["comparison"] if snapshot.is_file() else {}
        cells = module.get("cells", {})
        clock = module.get("ports", {}).get(f"in_{args.clock}", {}).get("bits", [])
        reset = module.get("ports", {}).get(f"in_{args.reset}", {}).get("bits", [])

        def allowed(cell):
            kind = cell["type"]
            if kind == "$dff":
                return (args.cycles and len(clock) == len(reset) == 1
                        and cell["connections"]["CLK"] == clock
                        and int(cell["parameters"]["CLK_POLARITY"], 2) == 1)
            return kind.startswith("$") and not re.match(
                r"\$_?(?:(?:s|a|al)?dff|ff|(?:(?:a)?d)?latch|sr|mem)", kind, re.I)

        if preparation.returncode or not checkpoint.is_file() or not snapshot.is_file():
            trace = (out / "prepare.log").read_text()
            if "not part of the design" in trace:
                state, reason = "UNSUPPORTED", "unresolved functional model"
            else:
                reason = "miter preparation failed; see prepare.log"
        elif any(not allowed(cell) for cell in cells.values()):
            state, reason = "UNSUPPORTED", "state outside the supported clock model"
        else:
            script.write_text(f"read_rtlil {yosys_path(checkpoint)}\n{sat}\n")
            with (out / "equivalence.log").open("w") as log:
                solver = subprocess.run(["yosys", "-s", script], stdout=log,
                                        stderr=subprocess.STDOUT, timeout=remaining())
            trace = (out / "equivalence.log").read_text()
            if solver.returncode == 0 and "no model found: SUCCESS!" in trace:
                state, reason = (("BOUNDED_PASS", f"{args.cycles} steps with synchronous reset at step 1")
                                 if args.cycles else ("PROVEN", "combinational SAT miter"))
            elif "model found: FAIL!" in trace:
                state, reason = "FAIL", "SAT found a counterexample"
            elif "Failed to import cell" in trace:
                state, reason = "UNSUPPORTED", "unsupported SAT cell"
    except subprocess.TimeoutExpired:
        state, reason = "TIMEOUT", "tool timed out"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        reason = str(error)
    (out / "equivalence.json").write_text(json.dumps({"status": state, "reason": reason,
                                                       "scope": "sequential_bounded" if args.cycles else "combinational"}, indent=2) + "\n")
    print(f"{state}: {reason}")
    return 0 if state in ("PROVEN", "BOUNDED_PASS") else 1


if __name__ == "__main__":
    sys.exit(main())
