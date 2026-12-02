#!/usr/bin/env python3
"""Bounded, reproducible ASAP7 synthesis experiments."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from asap7 import TRACKS, VTS, VT_TAGS, install_asap7, tt_libs
from flow import input_file, module_name, positive_int, nonnegative_float
from metrics import collect, liberty_match
from candidates import LIMITS, RULESET, choose


from frontier import has_timing_metrics, rank


def meets_targets(row, args):
    return (has_timing_metrics(row)
            and row["worst_slack_max"] >= args.min_setup_slack
            and row["worst_slack_min"] >= args.min_hold_slack
            and (args.area_budget is None or row["area"] <= args.area_budget))


def fingerprint(*paths):
    return tuple(hashlib.sha256(path.read_bytes()).hexdigest() for path in paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=tuple(LIMITS), default="normal")
    parser.add_argument("--track", choices=TRACKS, default="6")
    parser.add_argument("--vt", action="append", choices=VTS)
    parser.add_argument("--primary-vt", choices=VTS)
    parser.add_argument("--top", type=module_name, required=True)
    parser.add_argument("--sdc", type=input_file, required=True)
    parser.add_argument("--timeout", type=positive_int, default=300)
    parser.add_argument("--delay-ps", type=positive_int)
    parser.add_argument("--critical-signal", help="coarse RTL net to inspect for an internal critical endpoint")
    parser.add_argument("--no-clockgate", action="store_true")
    parser.add_argument("--abc-load-ff", type=nonnegative_float)
    parser.add_argument("--abc-driver-strength", type=positive_int, default=2)
    parser.add_argument("--dont-use", action="append", default=[])
    parser.add_argument("--area-budget", type=nonnegative_float)
    parser.add_argument("--min-setup-slack", type=nonnegative_float,
                        help="focused setup slack target in OpenSTA report units")
    parser.add_argument("--min-hold-slack", type=nonnegative_float,
                        help="focused hold slack target in OpenSTA report units")
    parser.add_argument("--activity-manifest", type=input_file,
                        help="JSON declaring a common workload/window and per-candidate gate activity")
    parser.add_argument("--min-activity-percent", type=nonnegative_float, default=80,
                        help="minimum OpenSTA pin activity coverage for power ranking")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("sources", type=input_file, nargs="+")
    args = parser.parse_args()
    focused = args.profile == "focused"
    if args.profile == "normal" and (args.critical_signal or args.delay_ps):
        parser.error("--critical-signal and --delay-ps apply to focused or explore")
    if args.profile != "normal" and args.abc_load_ff is not None and not args.delay_ps:
        parser.error("with --abc-load-ff, provide --delay-ps to enable the speed alternative")
    args.min_setup_slack = args.min_setup_slack or 0
    args.min_hold_slack = args.min_hold_slack or 0
    try:
        activity = json.loads(args.activity_manifest.read_text()) if args.activity_manifest else None
    except (OSError, ValueError) as error:
        parser.error(f"invalid activity manifest: {error}")
    if not 0 < args.min_activity_percent <= 100:
        parser.error("--min-activity-percent must be greater than 0 and at most 100")
    if args.activity_manifest and (not isinstance(activity, dict) or not activity.get("workload")
                                   or not activity.get("window") or not isinstance(activity.get("candidates"), dict)):
        parser.error("activity manifest needs workload, window and a candidates object")
    out = args.out.resolve()
    if args.primary_vt and args.primary_vt not in (args.vt or ["RVT"]):
        parser.error("--primary-vt must be in the selected libraries")
    out.mkdir(parents=True)
    (out / "candidates").mkdir()
    if activity:
        (out / "activity-manifest.json").write_text(json.dumps(activity, indent=2) + "\n")
    scripts = Path(__file__).resolve().parent
    flow = scripts / "flow.py"
    track = args.track
    vts = list(dict.fromkeys(args.vt or ["RVT"]))
    rows = []

    def execute(script, directory, arguments):
        log_path = directory / f"{script.stem}-{arguments[0]}.log"
        try:
            with log_path.open("w") as log:
                result = subprocess.run([sys.executable, script, *arguments], stdout=log,
                                        stderr=subprocess.STDOUT, timeout=args.timeout + 10)
        except subprocess.TimeoutExpired:
            return "TIMEOUT"
        if result.returncode == 0:
            return "COMPLETE"
        return "TIMEOUT" if "timed out after" in log_path.read_text() else "FAILED"

    pdk = out / "pdk" / track
    install_asap7(pdk, vts, track)
    libs = tt_libs(pdk, vts, track)
    common = ["--top", args.top, "--timeout", str(args.timeout)]
    for lib in libs:
        common.extend(("--lib", lib))
    inputs = (*args.sources, args.sdc, *libs)
    input_hashes = fingerprint(*inputs)
    sta_cache = {}
    plan = [("baseline", [], "fixed baseline")]
    for name, options, reason in plan:
        if fingerprint(*inputs) != input_hashes:
            parser.error("RTL, SDC or Liberty changed during candidate evaluation")
        group = f"{name}-{track}"
        folder = (out / ("baseline" if name == "baseline" else "candidates")) / group
        folder.mkdir(parents=True)
        synth, sta = folder / "synth", folder / "sta"
        start = time.monotonic()
        row = {"candidate": group, "track": track, "vt": vts, "options": options,
               "power": None, "candidate_reason": reason}
        flags = ["--asap7-primary-vt", args.primary_vt] if args.primary_vt else []
        if args.no_clockgate:
            flags.append("--no-clockgate")
        for pattern in args.dont_use:
            flags.extend(("--dont-use", pattern))
        if args.abc_load_ff is not None:
            height = "6t" if track == "6" else "75t"
            driver = f"BUFx{args.abc_driver_strength}_ASAP7_{height}_{VT_TAGS[args.primary_vt or vts[0]]}"
            flags.extend(("--abc-driver", driver, "--abc-load-ff", str(args.abc_load_ff)))
        row["options"] = flags + options
        status = execute(flow, folder, ["synth", *common, "--out", synth,
                                        *flags, *options, *args.sources])
        if status != "COMPLETE":
            row["status"] = f"SYNTH_{status}"
        elif name == "arith-tree" and not json.loads((synth / "arithmetic.json").read_text())["arith_tree_rewrites"]:
            row["status"] = "STRATEGY_NOT_APPLIED"
        else:
            same_netlist = fingerprint(synth / "mapped.v")
            row["netlist_sha256"] = same_netlist[0]
            previous = sta_cache.get(same_netlist)
            if previous:
                sta_source, original = previous
                row["sta_reused_from"] = original
                status = "COMPLETE"
            else:
                sta_source = sta
                status = execute(flow, folder, ["sta", *common, "--out", sta, "--netlist",
                                                synth / "mapped.v", "--sdc", args.sdc])
                if status == "COMPLETE":
                    sta_cache[same_netlist] = (sta, group)
            row["status"] = f"STA_{status}"
            if status == "COMPLETE":
                row.update(collect(synth, sta_source))
                if not row["constraints_complete"]:
                    row["status"] = "MISSING_CONSTRAINTS"
                elif not row["liberty_audit_ok"]:
                    row["status"] = "LIBERTY_AUDIT_FAILED"
                elif row["coverage_percent"] != 100 or not row["area_complete"]:
                    row["status"] = "INCOMPLETE_MAPPING"
                else:
                    row["status"] = "COMPLETE"
                if row["constraints_complete"]:
                    for label, mode in (("setup", "max"), ("hold", "min")):
                        slack = row.get(f"worst_slack_{mode}")
                        row[f"{label}_met"] = slack >= 0 if slack is not None else None
                entry = activity["candidates"].get(group) if activity and has_timing_metrics(row) else None
                if entry is not None:
                    kind = entry.get("format") if isinstance(entry, dict) else None
                    if kind not in ("vcd", "saif") or not entry.get("scope") or not entry.get("path"):
                        row["power_status"] = "INVALID_ACTIVITY"
                    elif entry.get("netlist_sha256") != same_netlist[0]:
                        row["power_status"] = "ACTIVITY_NETLIST_MISMATCH"
                    else:
                        trace = args.activity_manifest.parent / entry["path"]
                        power = folder / "power"
                        result = execute(flow, folder, ["power", *common, "--out", power, "--netlist",
                                         synth / "mapped.v", "--sdc", args.sdc, f"--activity-{kind}",
                                         trace, "--scope", entry["scope"]])
                        row["power_status"] = result
                        if result == "COMPLETE":
                            coverage = json.loads((power / "activity.json").read_text())
                            row["activity"] = coverage
                            if not liberty_match(synth, sta_source, power):
                                row["power_status"] = "LIBERTY_AUDIT_FAILED"
                            elif (coverage["coverage_percent"] or 0) < args.min_activity_percent:
                                row["power_status"] = "INSUFFICIENT_ACTIVITY"
                            else:
                                values = re.search(r"(?m)^Total\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+"
                                                   r"([-+\d.eE]+)\s+([-+\d.eE]+)", (power / "power.rpt").read_text())
                                if values:
                                    row["power"] = dict(zip(("internal", "switching", "leakage", "total"),
                                                            map(float, values.groups())))
        row["runtime_s"] = round(time.monotonic() - start, 3)
        if has_timing_metrics(row):
            row["targets_met"] = meets_targets(row, args)
        if name == "baseline":
            if args.profile == "normal":
                row["exploration_decision"] = "BASELINE_ONLY"
            elif not has_timing_metrics(row):
                row["exploration_decision"] = "STOP_INVALID_BASELINE"
            elif focused and row["targets_met"]:
                row["exploration_decision"] = "STOP_TARGETS_MET"
            else:
                objective = ("timing" if row["worst_slack_max"] < args.min_setup_slack
                             or row["worst_slack_min"] < args.min_hold_slack else "area")
                try:
                    path, candidates = choose(synth, sta, args.top, args.profile, objective,
                                              args.delay_ps, args.abc_load_ff is not None, args.critical_signal)
                except ValueError as error:
                    parser.error(str(error))
                row["critical_operator_path"] = path
                row["exploration_decision"] = "TRY_CANDIDATES" if candidates else "NO_APPLICABLE_STRATEGIES"
                plan.extend(candidates)
        rows.append(row)

    if fingerprint(*inputs) != input_hashes:
        parser.error("RTL, SDC or Liberty changed during candidate evaluation")
    front = rank(rows, args)
    (out / "summary.json").write_text(json.dumps(rows, indent=2) + "\n")
    (out / "pareto.json").write_text(json.dumps({track: front}, indent=2) + "\n")
    fields = ["candidate", "status", "area", "worst_slack_max", "worst_slack_min", "runtime_s",
              "setup_met", "hold_met", "sta_reused_from"]
    fields += ["targets_met", "exploration_decision", "candidate_reason"]
    (out / "targets.json").write_text(json.dumps({
        "profile": args.profile, "candidate_limit": LIMITS[args.profile], "ruleset": RULESET,
        "min_setup_slack": args.min_setup_slack, "min_hold_slack": args.min_hold_slack,
        "area_budget": args.area_budget, "delay_ps": args.delay_ps,
        "min_activity_percent": args.min_activity_percent,
    }, indent=2) + "\n")
    with (out / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# ASAP7 sweep", ""]
    for label in ("best_area", "best_timing", "best_power", "best_effort"):
        lines.append(f"- {label} — {front[label] or 'N/A'}")
    lines.extend(("", "| " + " | ".join(fields) + " |", "| " + " | ".join("---" for _ in fields) + " |"))
    lines.extend("| " + " | ".join(str(row.get(field, "N/A")) for field in fields) + " |" for row in rows)
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print(out / "summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
