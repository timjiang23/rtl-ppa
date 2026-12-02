#!/usr/bin/env python3
"""Compare two RTL revisions under one evaluation environment and search budget."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from asap7 import TRACKS, VTS
from candidates import LIMITS
from flow import input_file, module_name, nonnegative_float, positive_int
from frontier import has_timing_metrics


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
    parser.add_argument("--profile", choices=tuple(LIMITS), default="normal")
    parser.add_argument("--delay-ps", type=positive_int)
    parser.add_argument("--timeout", type=positive_int, default=300)
    parser.add_argument("--min-setup-slack", type=nonnegative_float)
    parser.add_argument("--min-hold-slack", type=nonnegative_float)
    parser.add_argument("--area-budget", type=nonnegative_float)
    parser.add_argument("--abc-load-ff", type=nonnegative_float)
    parser.add_argument("--original-activity", type=input_file)
    parser.add_argument("--revised-activity", type=input_file)
    parser.add_argument("--min-activity-percent", type=nonnegative_float, default=80)
    parser.add_argument("--no-clockgate", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if bool(args.original_activity) != bool(args.revised_activity):
        parser.error("supply both activity manifests for a power comparison")
    out = args.out.resolve()
    scripts = Path(__file__).resolve().parent
    identity = None
    comparison = {"frontiers": {}}
    try:
        out.mkdir(parents=True)
        common = ["--profile", args.profile, "--top", args.top, "--sdc", args.sdc, "--track", args.track]
        for name in ("delay_ps", "timeout", "min_setup_slack", "min_hold_slack", "area_budget",
                     "abc_load_ff", "min_activity_percent"):
            value = getattr(args, name)
            if value is not None:
                common.extend(("--" + name.replace("_", "-"), str(value)))
        for vt in args.vt or ["RVT"]:
            common.extend(("--vt", vt))
        if args.no_clockgate:
            common.append("--no-clockgate")
        warning = None
        for label in ("original", "revised"):
            destination = out / label
            manifest = getattr(args, f"{label}_activity")
            activity = ["--activity-manifest", manifest] if manifest else []
            subprocess.run([sys.executable, scripts / "sweep.py", *common, *activity,
                            "--out", destination, *getattr(args, label)], check=True)
            baseline = destination / "baseline" / f"baseline-{args.track}"
            synth, sta = baseline / "synth", baseline / "sta"
            rows = load(destination / "summary.json")
            row = rows[0]
            ranking = load(destination / "pareto.json")[args.track]
            by_name = {point["candidate"]: point for point in rows}
            comparison["frontiers"][label] = {
                "candidates_run": len(rows), "ranking": ranking,
                "area_timing": [by_name[name] for name in ranking["front"]],
                "area_timing_power": [by_name[name] for name in ranking["power_front"]],
                "power_formats": sorted({point["activity"]["format"] for point in rows
                                         if point["power"] is not None}),
                "best": {key: by_name.get(ranking[key])
                         for key in ("best_area", "best_timing", "best_power", "best_effort")},
            }
            if not has_timing_metrics(row) or not ranking["valid_candidates"]:
                warning = f"{label} has incomplete synthesis, Liberty or timing metrics"
            else:
                current = run_identity(synth, sta)
                current["synth_options"].pop("lib")
                current["search"] = load(destination / "targets.json")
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
            orig, revised = (comparison["frontiers"][label] for label in ("original", "revised"))
            comparison["best_delta_revised_minus_original"] = {
                point: {key: revised["best"][point][key] - orig["best"][point][key] for key in fields}
                for point, fields in (("best_area", ("area",)), ("best_timing", metrics[1:]))
            }
            if args.original_activity:
                first, second = map(load, (args.original_activity, args.revised_activity))
                formats = set(orig["power_formats"]) | set(revised["power_formats"])
                complete = all(run["ranking"]["power_candidates"] == run["ranking"]["valid_candidates"]
                               for run in (orig, revised))
                if (complete and len(formats) == 1
                        and all(first.get(key) == second.get(key) for key in ("workload", "window"))):
                    comparison["best_delta_revised_minus_original"]["best_power"] = {
                        "total": revised["best"]["best_power"]["power"]["total"]
                                 - orig["best"]["best_power"]["power"]["total"]}
                else:
                    comparison["power_comparison"] = "INCOMPARABLE_ACTIVITY"
        report = out / "rtl-comparison.json"
        report.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
        print(report)
        return 1 if warning else 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
