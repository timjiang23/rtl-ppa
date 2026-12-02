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
from metrics import collect


def presets(profile, delay):
    candidates = [("area", ["--abc-strategy", "area"]),
                  ("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)])]
    if profile != "quick":
        candidates.extend((arch, ["--adder-arch", arch]) for arch in ("han-carlson", "kogge-stone", "sklansky"))
        candidates.extend([("native-fa-ha", ["--asap7-adders"]),
                           ("clock-gating", ["--clockgate-min-ff", "4"])])
    if profile == "exhaustive":
        candidates.extend((f"{arch}-speed", ["--adder-arch", arch, "--abc-strategy", "speed",
                                             "--abc-delay-ps", str(delay)])
                          for arch in ("brent-kung", "han-carlson", "kogge-stone", "sklansky"))
        candidates.extend([("booth", ["--mul-arch", "booth"]),
                           ("native-area", ["--asap7-adders", "--abc-strategy", "area"])])
    return candidates


def timing_cost(row):
    return row["area"], -row["worst_slack_max"], -row["worst_slack_min"]


def dominates(a, b):
    left, right = timing_cost(a), timing_cost(b)
    return all(x <= y for x, y in zip(left, right)) and left != right


def has_timing_metrics(row):
    return (row["status"] == "COMPLETE" and row.get("area") is not None
            and row.get("coverage_percent") == 100 and row.get("time_unit")
            and row.get("capacitance_unit")
            and "worst_slack_max" in row and "worst_slack_min" in row)


def meets_targets(row, args):
    return (has_timing_metrics(row)
            and row["worst_slack_max"] >= args.min_setup_slack
            and row["worst_slack_min"] >= args.min_hold_slack
            and (args.area_budget is None or row["area"] <= args.area_budget))


def proof_priority(jobs, area_budget):
    """Baseline and workload runs stay visible, then favor useful measured trade-offs."""
    fixed = [job for job in jobs if job[0]["candidate"].startswith("baseline-") or job[0]["power"] is not None]
    pending = [job for job in jobs if job not in fixed and has_timing_metrics(job[0])]
    feasible = [job for job in pending if min(job[0]["worst_slack_max"], job[0]["worst_slack_min"]) >= 0]
    preferred = []
    within_area = [job for job in pending if area_budget is not None and job[0]["area"] <= area_budget]
    if within_area:
        preferred.append(max(within_area, key=lambda job: job[0]["worst_slack_max"]))
    if feasible:
        preferred.extend((max(feasible, key=lambda job: job[0]["worst_slack_max"]),
                          min(feasible, key=lambda job: timing_cost(job[0]))))
    front = [job for job in pending if not any(dominates(other[0], job[0]) for other in pending)]
    ranked = fixed + preferred + sorted(front, key=lambda job: timing_cost(job[0])) + pending
    unique = {}
    for job in ranked:
        unique.setdefault(job[0]["candidate"], job)
    return list(unique.values())


def fingerprint(*paths):
    return tuple(hashlib.sha256(path.read_bytes()).hexdigest() for path in paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("focused", "quick", "standard", "exhaustive"), default="quick")
    parser.add_argument("--track", action="append", choices=TRACKS)
    parser.add_argument("--vt", action="append", choices=VTS)
    parser.add_argument("--primary-vt", choices=VTS)
    parser.add_argument("--formal-cycles", type=positive_int)
    parser.add_argument("--clock", type=module_name)
    parser.add_argument("--reset", type=module_name)
    parser.add_argument("--top", type=module_name, required=True)
    parser.add_argument("--sdc", type=input_file, required=True)
    parser.add_argument("--timeout", type=positive_int, default=300)
    parser.add_argument("--delay-ps", type=positive_int, action="append")
    parser.add_argument("--abc-load-ff", type=nonnegative_float)
    parser.add_argument("--abc-driver-strength", type=positive_int, default=2)
    parser.add_argument("--dont-use", action="append", default=[])
    parser.add_argument("--area-budget", type=nonnegative_float)
    parser.add_argument("--min-setup-slack", type=nonnegative_float,
                        help="focused setup slack target in OpenSTA report units")
    parser.add_argument("--min-hold-slack", type=nonnegative_float,
                        help="focused hold slack target in OpenSTA report units")
    parser.add_argument("--formal-limit", type=positive_int,
                        help="maximum unique formal runs per track, including the baseline")
    parser.add_argument("--formal-timeout", type=positive_int, help="total seconds per equivalence run")
    parser.add_argument("--activity-manifest", type=input_file,
                        help="JSON declaring a common workload/window and per-candidate gate activity")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("sources", type=input_file, nargs="+")
    args = parser.parse_args()
    focused = args.profile == "focused"
    if not focused and any(target is not None for target in (args.min_setup_slack, args.min_hold_slack)):
        parser.error("slack targets require --profile focused")
    if not args.delay_ps and (not focused or args.abc_load_ff is not None):
        parser.error("--delay-ps is required for this strategy")
    if focused and len(set(args.delay_ps or [])) > 1:
        parser.error("focused accepts at most one delay target")
    if focused and args.delay_ps and args.abc_load_ff is None:
        parser.error("focused uses ABC Area without driver/load; omit --delay-ps")
    args.min_setup_slack = args.min_setup_slack or 0
    args.min_hold_slack = args.min_hold_slack or 0
    if any((args.formal_cycles, args.clock, args.reset)) and not (
            args.formal_cycles and args.formal_cycles >= 2 and args.clock and args.reset
            and args.clock != args.reset):
        parser.error("provide --formal-cycles (at least 2), --clock and a distinct --reset together")
    activity = json.loads(args.activity_manifest.read_text()) if args.activity_manifest else None
    if activity and not all(activity.get(key) for key in ("workload", "window", "candidates")):
        parser.error("activity manifest needs workload, window and candidates")
    out = args.out.resolve()
    if args.primary_vt and args.primary_vt not in (args.vt or ["RVT"]):
        parser.error("--primary-vt must be in the selected libraries")
    out.mkdir(parents=True)
    (out / "candidates").mkdir()
    if activity:
        (out / "activity-manifest.json").write_text(json.dumps(activity, indent=2) + "\n")
    scripts = Path(__file__).resolve().parent
    flow = scripts / "flow.py"
    tracks = list(dict.fromkeys(args.track or ["6"]))
    vts = list(dict.fromkeys(args.vt or ["RVT"]))
    rows = []

    def execute(script, directory, arguments, timeout=None):
        log_path = directory / f"{script.stem}-{arguments[0]}.log"
        try:
            with log_path.open("w") as log:
                result = subprocess.run([sys.executable, script, *arguments], stdout=log,
                                        stderr=subprocess.STDOUT, timeout=(timeout or args.timeout) + 10)
        except subprocess.TimeoutExpired:
            return "TIMEOUT"
        if result.returncode == 0:
            return "COMPLETE"
        return "TIMEOUT" if "timed out after" in log_path.read_text() else "FAILED"

    delays = list(dict.fromkeys(args.delay_ps or []))
    if focused:
        plan = ([("area", ["--abc-strategy", "area"])] if args.abc_load_ff is None
                else [("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delays[0])])])
    else:
        plan = presets(args.profile, delays[0])
        plan.extend((f"speed-{delay}ps", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)])
                    for delay in delays[1:])
        if args.abc_load_ff is not None:
            plan = [(name, options) for name, options in plan if "area" not in options]

    for track in tracks:
        pdk = out / "pdk" / track
        install_asap7(pdk, vts, track)
        libs = tt_libs(pdk, vts, track)
        common = ["--top", args.top, "--timeout", str(args.timeout)]
        for lib in libs:
            common.extend(("--lib", lib))
        proof_jobs = []
        sta_cache = {}
        baseline = None
        for name, options in [("baseline", []), *plan]:
            if focused and name != "baseline" and baseline["exploration_decision"] != "TRY_ABC":
                continue
            group = f"{name}-{track}"
            folder = (out / ("baseline" if name == "baseline" else "candidates")) / group
            folder.mkdir(parents=True)
            synth, sta, equiv = (folder / step for step in ("synth", "sta", "equivalence"))
            start = time.monotonic()
            row = {"candidate": group, "track": track, "vt": vts, "options": options,
                   "formal": "NOT_RUN", "power": None}
            flags = ["--asap7-primary-vt", args.primary_vt] if args.primary_vt else []
            for pattern in args.dont_use:
                flags.extend(("--dont-use", pattern))
            if args.abc_load_ff is not None:
                height = "6t" if track == "6" else "75t"
                driver = f"BUFx{args.abc_driver_strength}_ASAP7_{height}_{VT_TAGS[args.primary_vt or vts[0]]}"
                flags.extend(("--abc-driver", driver, "--abc-load-ff", str(args.abc_load_ff)))
            row["options"] = flags + options
            status = execute(flow, folder, ["synth", *common, "--functional-models", "--out", synth,
                                            *flags, *options, *args.sources])
            if status != "COMPLETE":
                row["status"] = f"SYNTH_{status}"
            else:
                same_netlist = fingerprint(synth / "mapped.v")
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
                    row["status"] = "COMPLETE" if row["constraints_complete"] else "MISSING_CONSTRAINTS"
                    if row["constraints_complete"]:
                        for label, mode in (("setup", "max"), ("hold", "min")):
                            slack = row.get(f"worst_slack_{mode}")
                            row[f"{label}_met"] = slack >= 0 if slack is not None else None
                    if row["status"] == "COMPLETE" and "--clockgate-min-ff" in options and not row["arithmetic_cells"]["ICG"]:
                        row["status"] = "NO_ELIGIBLE_CLOCK_GATES"
                    if row["status"] == "COMPLETE":
                        if not focused or meets_targets(row, args):
                            proof_jobs.append((row, folder, synth, equiv))
                        else:
                            row["formal_reason"] = "outside focused PPA targets"
                    entry = activity["candidates"].get(group) if activity else None
                    if entry:
                        kind = entry.get("format")
                        if kind not in ("vcd", "saif") or not entry.get("scope") or not entry.get("path"):
                            row["power_status"] = "INVALID_ACTIVITY"
                        else:
                            trace = args.activity_manifest.parent / entry["path"]
                            power = folder / "power"
                            result = execute(flow, folder, ["power", *common, "--out", power, "--netlist",
                                             synth / "mapped.v", "--sdc", args.sdc, f"--activity-{kind}",
                                             trace, "--scope", entry["scope"]])
                            row["power_status"] = result
                            if result == "COMPLETE":
                                values = re.search(r"(?m)^Total\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+"
                                                   r"([-+\d.eE]+)\s+([-+\d.eE]+)", (power / "power.rpt").read_text())
                                if values:
                                    row["power"] = dict(zip(("internal", "switching", "leakage", "total"),
                                                            map(float, values.groups())))
            row["runtime_s"] = round(time.monotonic() - start, 3)
            if focused:
                if has_timing_metrics(row):
                    row["targets_met"] = meets_targets(row, args)
                if name == "baseline":
                    baseline = row
                    if not has_timing_metrics(row):
                        row["exploration_decision"] = "STOP_INVALID_BASELINE"
                    elif row["targets_met"]:
                        row["exploration_decision"] = "STOP_TARGETS_MET"
                    else:
                        row["exploration_decision"] = "TRY_ABC"
            rows.append(row)

        proof_cache = {}
        formal_runs = 0
        formal_timeout = args.formal_timeout or args.timeout
        if args.formal_limit is not None:
            proof_jobs = proof_priority(proof_jobs, args.area_budget)
        for row, folder, synth, equiv in proof_jobs:
            key = fingerprint(synth / "mapped.v", synth / "cells.functional.v")
            if key in proof_cache:
                row["formal"], row["formal_reused_from"] = proof_cache[key]
                continue
            if args.formal_limit is not None and formal_runs >= args.formal_limit:
                row["formal_reason"] = "proof budget exhausted"
                continue
            formal_runs += 1
            command = ["--top", args.top, "--gate", synth / "mapped.v", "--out", equiv,
                       "--models", synth / "cells.functional.v", "--timeout", str(formal_timeout)]
            if args.formal_cycles:
                command.extend(("--cycles", str(args.formal_cycles), "--clock", args.clock,
                                "--reset", args.reset))
            for src in args.sources:
                command.extend(("--gold", src))
            started = time.monotonic()
            proof = execute(scripts / "equivalence.py", folder, command, timeout=formal_timeout)
            result = equiv / "equivalence.json"
            row["formal"] = json.loads(result.read_text())["status"] if result.is_file() else (
                "TIMEOUT" if proof == "TIMEOUT" else "UNKNOWN")
            row["formal_runtime_s"] = round(time.monotonic() - started, 3)
            row["runtime_s"] = round(row["runtime_s"] + row["formal_runtime_s"], 3)
            proof_cache[key] = (row["formal"], row["candidate"])

    valid = [r for r in rows if has_timing_metrics(r) and r["formal"] == "PROVEN"
             and (not focused or r["targets_met"])]
    fronts = {}
    for track in tracks:
        group = [r for r in valid if r["track"] == track]
        units = {(r["time_unit"], r["capacitance_unit"]) for r in group}
        if len(units) != 1 or any(None in pair for pair in units):
            group = []
        feasible = [r for r in group if min(r["worst_slack_max"], r["worst_slack_min"]) >= 0]
        budget = [r for r in group if args.area_budget is not None and r["area"] <= args.area_budget]
        powered = [r for r in group if r["power"] is not None]
        def power_dominates(a, b):
            a_cost = (*timing_cost(a), a["power"]["total"])
            b_cost = (*timing_cost(b), b["power"]["total"])
            return all(x <= y for x, y in zip(a_cost, b_cost)) and a_cost != b_cost
        power_feasible = [r for r in feasible if r["power"] is not None]
        provisional = [r for r in rows if r["track"] == track and has_timing_metrics(r)
                       and r["formal"] in ("PROVEN", "BOUNDED_PASS", "NOT_RUN", "UNKNOWN", "TIMEOUT")]
        provisional_units = {(r["time_unit"], r["capacitance_unit"]) for r in provisional}
        if len(provisional_units) != 1:
            provisional = []
        fronts[track] = {
            "provisional_front": [r["candidate"] for r in provisional
                                  if not any(dominates(other, r) for other in provisional)],
            **({"focused_recommendation": min(group, key=timing_cost)["candidate"] if group else None}
               if focused else {}),
            "front": [r["candidate"] for r in group if not any(dominates(other, r) for other in group)],
            "min_area_timing_met": min(feasible, key=lambda r: r["area"])["candidate"] if feasible else None,
            "max_setup_slack_within_budget": max(budget, key=lambda r: r["worst_slack_max"])["candidate"] if budget else None,
            "power_front": [r["candidate"] for r in powered
                            if not any(power_dominates(other, r) for other in powered)],
            "min_power_timing_met": (min(power_feasible, key=lambda r: r["power"]["total"])["candidate"]
                                     if power_feasible else None),
        }
    (out / "summary.json").write_text(json.dumps(rows, indent=2) + "\n")
    (out / "pareto.json").write_text(json.dumps(fronts, indent=2) + "\n")
    fields = ["candidate", "status", "formal", "area", "worst_slack_max", "worst_slack_min", "runtime_s",
              "setup_met", "hold_met", "formal_runtime_s", "formal_reused_from", "sta_reused_from"]
    if focused:
        fields += ["targets_met", "exploration_decision"]
        (out / "targets.json").write_text(json.dumps({
            "min_setup_slack": args.min_setup_slack, "min_hold_slack": args.min_hold_slack,
            "area_budget": args.area_budget,
        }, indent=2) + "\n")
    with (out / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# ASAP7 sweep", "", "| " + " | ".join(fields) + " |", "| " + " | ".join("---" for _ in fields) + " |"]
    lines.extend("| " + " | ".join(str(row.get(field, "N/A")) for field in fields) + " |" for row in rows)
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print(out / "summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
