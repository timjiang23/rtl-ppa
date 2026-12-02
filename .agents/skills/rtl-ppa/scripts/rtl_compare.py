#!/usr/bin/env python3
"""Compare two RTL revisions using one fixed synthesis and timing configuration."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from asap7 import TRACKS, VTS
from flow import input_file, module_name
from sweep import has_timing_metrics


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_identity(synth, sta):
    synthesis = load(synth / "inputs.json")
    timing = load(sta / "inputs.json")
    options = {k: v for k, v in synthesis["args"].items() if k not in ("out", "sources")}

    def version(log):
        return log.read_text(encoding="utf-8").splitlines()[-1]

    return {
        "synth_options": options,
        "effective_liberties": [lib["effective_sha256"] for lib in load(
            synth / "liberty-audit.json")["libraries"]],
        "sdc_sha256": timing["input_sha256"][timing["args"]["sdc"]],
        "policy": load(synth / "synthesis-policy.json"),
        "versions": [version(dirpath / name) for dirpath, name in (
            (synth, "version.log"), (synth, "abc-version.log"), (sta, "version.log"))],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", required=True, type=module_name)
    parser.add_argument("--original", required=True, action="append", type=input_file)
    parser.add_argument("--revised", required=True, action="append", type=input_file)
    parser.add_argument("--sdc", required=True, type=input_file)
    parser.add_argument("--track", choices=TRACKS, default="6")
    parser.add_argument("--vt", choices=VTS, action="append")
    parser.add_argument("--no-clockgate", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    scripts = Path(__file__).resolve().parent
    identity = None
    comparison = {}
    try:
        out.mkdir(parents=True)
        common = ["--profile", "normal", "--top", args.top, "--sdc", args.sdc, "--track", args.track]
        for vt in args.vt or ["RVT"]:
            common.extend(("--vt", vt))
        if args.no_clockgate:
            common.append("--no-clockgate")
        warning = None
        for label in ("original", "revised"):
            destination = out / label
            subprocess.run([sys.executable, scripts / "sweep.py", *common, "--out", destination,
                            *getattr(args, label)], check=True)
            baseline = destination / "baseline" / f"baseline-{args.track}"
            synth, sta = baseline / "synth", baseline / "sta"
            row = load(destination / "summary.json")[0]
            if not has_timing_metrics(row):
                warning = f"{label} has incomplete synthesis, Liberty or timing metrics"
            else:
                current = run_identity(synth, sta)
                current["synth_options"].pop("lib")
                current["report_units"] = (row["time_unit"], row["capacitance_unit"])
                if identity is not None and identity != current:
                    warning = "the revisions used different PPA configurations"
                identity = current
            comparison[label] = row
        metrics = ("area", "worst_slack_max", "worst_slack_min")
        comparison["configuration"] = identity
        comparison["status"] = "INCOMPARABLE" if warning else "COMPLETE"
        comparison["reason"] = warning
        if not warning:
            comparison["delta_revised_minus_original"] = {
                key: comparison["revised"][key] - comparison["original"][key] for key in metrics}
        report = out / "rtl-comparison.json"
        report.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
        print(report)
        return 1 if warning else 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
