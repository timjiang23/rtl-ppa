#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then
  echo "usage: bash frontier_power.sh FRONTIER_RESULTS NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi

skill="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
bench="$skill/assets/frontier-bench"
results="$(realpath "$1")"
out="$(realpath -m "$2")"
mkdir -- "$out"
for track in 6 7.5; do
  manifest="$out/activity-$track.json"
  python3 - "$results/$track-add64" "$manifest" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

root, output = map(Path, sys.argv[1:])
candidates = {}
for group in (*root.glob("baseline/*"), *root.glob("candidates/*")):
    trace = group / "trace.vcd"
    assert trace.is_file(), trace
    candidates[group.name] = {
        "format": "vcd", "path": str(trace), "scope": "tb/dut",
        "netlist_sha256": hashlib.sha256((group / "synth/mapped.v").read_bytes()).hexdigest(),
    }
output.write_text(json.dumps({"workload": "add64-frontier-260", "window": "0-260501ps",
                              "candidates": candidates}, indent=2) + "\n")
PY
  python3 "$skill/scripts/sweep.py" --profile explore --delay-ps 750 --track "$track" --top add64 \
    --sdc "$bench/clock.sdc" --activity-manifest "$manifest" --out "$out/$track" "$bench/datapath.sv"
  python3 - "$out/$track" "$track" <<'PY'
import json
from pathlib import Path
import sys

out, track = Path(sys.argv[1]), sys.argv[2]
rows = json.loads((out / "summary.json").read_text())
ranking = json.loads((out / "pareto.json").read_text())[track]
assert rows and all(row.get("power_status") == "COMPLETE" and row.get("power") for row in rows)
assert ranking["power_candidates"] == ranking["valid_candidates"] == len(rows)
assert ranking["best_power"]
print(f"{track} power frontier PASS")
PY
done
