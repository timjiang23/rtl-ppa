"""Metrics taken from completed synthesis and OpenSTA reports."""
import json
import re


def collect(synth, sta):
    audits = [synth / "liberty-audit.json", sta / "liberty-audit.json"]
    audit_ok = False
    if all(path.is_file() for path in audits):
        synthesis, timing_audit = (json.loads(path.read_text()) for path in audits)
        audit_ok = (not synthesis["unit_conflicts"] and not timing_audit["unit_conflicts"]
                    and [lib["effective_sha256"] for lib in synthesis["libraries"]]
                    == [lib["effective_sha256"] for lib in timing_audit["libraries"]])
    mapping = json.loads((synth / "mapping.json").read_text())
    area_text = (synth / "area.rpt").read_text()
    number = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
    area = re.search(rf"(?m)^\s*\d+\s+({number})\s+cells\s*$", area_text)
    rows = re.findall(rf"(?m)^\s*\d+\s+({number})\s+(\S+)\s*$", area_text)
    known = dict((name, float(value)) for value, name in rows if name in mapping["cell_counts"] and float(value) > 0)
    full_area = area is not None and set(known) == set(mapping["cell_counts"]) and not mapping["non_liberty_cell_counts"]
    timing = (sta / "sta.log").read_text()
    slacks = {f"{metric.replace(' ', '_')}_{mode}": float(value)
              for metric, mode, value in re.findall(
                  r"(?m)^(worst slack|wns|tns) (max|min) ([-+\d.eE]+)\s*$", timing)}
    time_unit = re.search(r"(?m)^\s*time\s+(\S+)\s*$", timing)
    cap_unit = re.search(r"(?m)^\s*capacitance\s+(\S+)\s*$", timing)
    sections = timing.split("=== min timing ===")
    complete = ("Startpoint:" in sections[0] and len(sections) == 2
                and "Startpoint:" in sections[1]
                and not re.search(r"unconstrained endpoint|missing set_(?:input|output)_delay|registers with no clock",
                                  timing, re.I))
    sequential = sum(value for name, value in known.items() if name.startswith(("DFF", "ICG", "LATCH")))
    return {
        "area": float(area[1]) if full_area else None,
        "area_complete": full_area,
        "liberty_audit_ok": audit_ok,
        "missing_positive_area_cells": sorted(set(mapping["cell_counts"]) - set(known)),
        "sequential_area_asap7_rounded": sequential if full_area else None,
        "combinational_area_asap7_rounded": sum(known.values()) - sequential if full_area else None,
        "arithmetic_cells": {prefix: sum(count for name, count in mapping["cell_counts"].items()
                                          if name.startswith(prefix)) for prefix in ("FA", "HA", "ICG")},
        "time_unit": time_unit[1] if time_unit else None,
        "capacitance_unit": cap_unit[1] if cap_unit else None,
        "constraints_complete": complete,
        "critical_path": "\n".join(re.findall(r"(?m)^(?:Startpoint:|Endpoint:).*", sections[0])[:2]) or None,
        **slacks, **mapping,
    }
