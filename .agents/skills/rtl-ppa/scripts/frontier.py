"""Rank valid PPA points and report feasibility separately."""
from math import isfinite


def has_timing_metrics(row):
    return (row["status"] == "COMPLETE" and row.get("coverage_percent") == 100
            and row.get("liberty_audit_ok") and row.get("time_unit") and row.get("capacitance_unit")
            and all(row.get(key) is not None and isfinite(row[key])
                    for key in ("area", "worst_slack_max", "worst_slack_min")))


def timing_cost(row):
    return row["area"], -row["worst_slack_max"], -row["worst_slack_min"]


def nondominated(rows, cost):
    scores = [(row["candidate"], cost(row)) for row in rows]
    return [name for name, score in scores
            if not any(other != score and all(a <= b for a, b in zip(other, score))
                       for _, other in scores)]


def rank(rows, args):
    group = [row for row in rows if has_timing_metrics(row)]
    if len({(row["time_unit"], row["capacitance_unit"]) for row in group}) != 1:
        group = []
    targets = [row for row in group if row["targets_met"]]
    feasible = [row for row in group if min(row["worst_slack_max"], row["worst_slack_min"]) >= 0]
    budget = [row for row in group if args.area_budget is not None and row["area"] <= args.area_budget]
    powered = [row for row in group if row["power"] is not None]

    def best(pool, cost):
        return min(pool, key=cost)["candidate"] if pool else None

    def timing(row):
        return -row["worst_slack_max"], -row["worst_slack_min"], row["area"]

    def power(row):
        return row["power"]["total"]

    def effort(row):
        setup = max(0, args.min_setup_slack - row["worst_slack_max"])
        hold = max(0, args.min_hold_slack - row["worst_slack_min"])
        overage = max(0, row["area"] - args.area_budget) if args.area_budget is not None else 0
        return max(setup, hold), setup + hold, overage, *timing_cost(row)

    return {
        "front": nondominated(group, timing_cost),
        "target_front": nondominated(targets, timing_cost),
        "best_effort": best(group, effort),
        "best_area": best(group, timing_cost),
        "best_timing": best(group, timing),
        "best_power": best(powered, power),
        "valid_candidates": len(group),
        "power_candidates": len(powered),
        "min_area_timing_met": best(feasible, timing_cost),
        "max_setup_slack_within_budget": best(budget, timing),
        "power_front": nondominated(powered, lambda row: (*timing_cost(row), power(row))),
        "min_power_timing_met": best([row for row in feasible if row["power"] is not None], power),
        **({"focused_recommendation": best(targets, timing_cost)} if args.profile == "focused" else {}),
    }
