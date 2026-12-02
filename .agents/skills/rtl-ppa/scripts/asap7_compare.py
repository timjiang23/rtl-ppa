#!/usr/bin/env python3
"""Compare ASAP7 6-track and 7.5-track with the same RTL and SDC."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from asap7 import TRACKS, VTS, install_asap7, tt_libs
from flow import input_file, module_name, positive_int


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", required=True, type=module_name)
    parser.add_argument("--sdc", required=True, type=input_file)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--vt", action="append", choices=VTS)
    parser.add_argument("--primary-vt", choices=VTS)
    parser.add_argument("--asap7-adders", action="store_true")
    parser.add_argument("--clockgate-min-ff", type=positive_int)
    parser.add_argument("--abc-strategy", choices=("default", "area", "speed"), default="default")
    parser.add_argument("--abc-delay-ps", type=positive_int)
    parser.add_argument("--functional-models", action="store_true")
    parser.add_argument("--incdir", action="append", default=[])
    parser.add_argument("--define", action="append", default=[])
    parser.add_argument("sources", nargs="+", type=input_file)
    args = parser.parse_args()
    vts = list(dict.fromkeys(args.vt or ["RVT"]))
    if args.primary_vt and args.primary_vt not in vts:
        parser.error("--primary-vt must be among the selected --vt libraries")
    out = args.out.expanduser().resolve()
    flow = Path(__file__).resolve().with_name("flow.py")
    options = ["--abc-strategy", args.abc_strategy]
    for flag, values in (("--incdir", args.incdir), ("--define", args.define),
                         ("--asap7-primary-vt", [args.primary_vt]),
                         ("--abc-delay-ps", [args.abc_delay_ps]),
                         ("--clockgate-min-ff", [args.clockgate_min_ff])):
        for value in values:
            if value is not None:
                options.extend((flag, str(value)))
    if args.asap7_adders:
        options.append("--asap7-adders")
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
            subprocess.run([sys.executable, flow, "synth", *common, *options,
                            "--out", synth, *args.sources], check=True)
            subprocess.run([sys.executable, flow, "sta", *common, "--sdc", args.sdc,
                            "--netlist", synth / "mapped.v", "--out", sta], check=True)
            area = (synth / "area.rpt").read_text(encoding="utf-8")
            match = re.search(r"(?m)^\s*\d+\s+([\d.eE+-]+)\s+cells\s*$", area)
            timing = (sta / "sta.log").read_text(encoding="utf-8")
            slack = {f"{metric.replace(' ', '_')}_{mode}": float(value)
                     for metric, mode, value in re.findall(
                         r"(?m)^(worst slack|wns|tns) (max|min) ([-+\d.eE]+)\s*$", timing)}
            results[track] = {
                "cell_area_in_liberty_units": float(match[1]) if match else None,
                "timing_in_sdc_units": slack,
                "mapping": json.loads((synth / "mapping.json").read_text(encoding="utf-8")),
            }
        summary = out / "comparison.json"
        summary.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(summary)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
