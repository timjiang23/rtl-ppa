#!/usr/bin/env python3
"""Compare ASAP7 6-track and 7.5-track with the same RTL and SDC."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from asap7 import TRACKS, VTS, VT_TAGS, install_asap7, tt_libs
from flow import input_file, module_name, positive_int, nonnegative_float
from arithmetic import ADDERS, MULTIPLIERS
from metrics import collect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", required=True, type=module_name)
    parser.add_argument("--sdc", required=True, type=input_file)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--vt", action="append", choices=VTS)
    parser.add_argument("--primary-vt", choices=VTS)
    parser.add_argument("--arith-tree", action="store_true")
    parser.add_argument("--asap7-adders", action="store_true")
    parser.add_argument("--clockgate-min-ff", type=positive_int)
    parser.add_argument("--abc-strategy", choices=("default", "area", "speed"), default="default")
    parser.add_argument("--abc-delay-ps", type=positive_int)
    parser.add_argument("--abc-load-ff", type=nonnegative_float)
    parser.add_argument("--abc-sizing", action="store_true")
    parser.add_argument("--no-clockgate", action="store_true")
    parser.add_argument("--abc-driver-strength", type=positive_int, default=2)
    parser.add_argument("--adder-arch", choices=ADDERS, default="default")
    parser.add_argument("--mul-arch", choices=MULTIPLIERS, default="default")
    parser.add_argument("--dont-use", action="append", default=[])
    parser.add_argument("--functional-models", action="store_true")
    parser.add_argument("--incdir", action="append", default=[])
    parser.add_argument("--define", action="append", default=[])
    parser.add_argument("sources", nargs="+", type=input_file)
    args = parser.parse_args()
    vts = list(dict.fromkeys(args.vt or ["RVT"]))
    if args.abc_sizing and args.abc_load_ff is None:
        parser.error("--abc-sizing requires --abc-load-ff")
    if args.primary_vt and args.primary_vt not in vts:
        parser.error("--primary-vt must be among the selected --vt libraries")
    out = args.out.expanduser().resolve()
    flow = Path(__file__).resolve().with_name("flow.py")
    options = ["--abc-strategy", args.abc_strategy, "--adder-arch", args.adder_arch,
               "--mul-arch", args.mul_arch]
    for pattern in args.dont_use:
        options.extend(("--dont-use", pattern))
    for flag, values in (("--incdir", args.incdir), ("--define", args.define),
                         ("--asap7-primary-vt", [args.primary_vt]),
                         ("--abc-delay-ps", [args.abc_delay_ps]),
                         ("--clockgate-min-ff", [args.clockgate_min_ff])):
        for value in values:
            if value is not None:
                options.extend((flag, str(value)))
    if args.arith_tree:
        options.append("--arith-tree")
    if args.asap7_adders:
        options.append("--asap7-adders")
    if args.abc_sizing:
        options.append("--abc-sizing")
    if args.no_clockgate:
        options.append("--no-clockgate")
    if args.functional_models:
        options.append("--functional-models")
    try:
        out.mkdir(parents=True)
        results = {}
        for track in TRACKS:
            root = out / f"track-{track}"
            pdk, synth, sta = (root / name for name in ("pdk", "synth", "sta"))
            install_asap7(pdk, vts, track)
            common = ["--top", args.top]
            for lib in tt_libs(pdk, vts, track):
                common.extend(("--lib", lib))
            driver_options = []
            if args.abc_load_ff is not None:
                height = "6t" if track == "6" else "75t"
                driver = f"BUFx{args.abc_driver_strength}_ASAP7_{height}_{VT_TAGS[args.primary_vt or vts[0]]}"
                driver_options = ["--abc-driver", driver, "--abc-load-ff", str(args.abc_load_ff)]
            subprocess.run([sys.executable, flow, "synth", *common, *options, *driver_options,
                            "--out", synth, *args.sources], check=True)
            subprocess.run([sys.executable, flow, "sta", *common, "--sdc", args.sdc,
                            "--netlist", synth / "mapped.v", "--out", sta], check=True)
            metrics = collect(synth, sta)
            results[track] = {
                "cell_area_in_liberty_units": metrics["area"],
                "timing_in_sdc_units": {key: value for key, value in metrics.items()
                                        if key.startswith(("worst_slack_", "wns_", "tns_"))},
                "mapping": json.loads((synth / "mapping.json").read_text(encoding="utf-8")),
                "metrics": metrics,
            }
        units = {(record["metrics"]["time_unit"], record["metrics"]["capacitance_unit"])
                 for record in results.values()}
        if len(units) != 1 or any(None in unit for unit in units):
            raise ValueError("report time or capacitance units differ between tracks")
        summary = out / "comparison.json"
        summary.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(summary)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
