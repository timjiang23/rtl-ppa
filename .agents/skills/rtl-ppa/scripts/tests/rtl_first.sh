#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 ]]; then
  echo "usage: bash rtl_first.sh NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi

skill="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
bench="$skill/assets/p0-bench"
out="$1"
mkdir -- "$out"
sweep=(python3 "$skill/scripts/sweep.py" --top prefix_odd --sdc "$bench/virtual.sdc")
"${sweep[@]}" --out "$out/normal" "$bench/datapath.v"
"${sweep[@]}" --profile focused --out "$out/focused-stop" "$bench/datapath.v"
"${sweep[@]}" --profile focused --delay-ps 800 --min-setup-slack 980 \
  --out "$out/focused" "$bench/datapath.v"
python3 "$skill/scripts/sweep.py" --profile explore --top unsigned_multiplier --delay-ps 800 \
  --sdc "$bench/virtual.sdc" --out "$out/explore" "$bench/datapath.v"
"${sweep[@]}" --vt RVT --vt LVT --vt SLVT --primary-vt LVT \
  --out "$out/mixed" "$bench/datapath.v"
python3 "$skill/scripts/rtl_compare.py" --top prefix_odd --sdc "$bench/virtual.sdc" \
  --original "$bench/datapath.v" --revised "$bench/revised.v" --out "$out/compare"

python3 - "$out" <<'PYCODE'
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
for profile, upper in (("normal", 1), ("focused-stop", 1), ("focused", 4), ("explore", 8), ("mixed", 1)):
    rows = json.loads((out / profile / "summary.json").read_text())
    assert 1 <= len(rows) <= upper, rows
    assert all(row["status"] == "COMPLETE" and row["coverage_percent"] == 100
               and row["liberty_audit_ok"] and row["constraints_complete"] for row in rows)
    assert rows[0]["candidate"] == "baseline-6"
    assert not any("formal" in key.lower() for row in rows for key in row)
    if profile == "focused-stop":
        assert rows[0]["exploration_decision"] == "STOP_TARGETS_MET"
    if profile == "focused":
        assert len(rows) == 4 and "han-carlson-6" in {row["candidate"] for row in rows}
    if profile == "explore":
        assert {"local-booth-6", "native-fa-ha-6"} <= {row["candidate"] for row in rows}
comparison = json.loads((out / "compare" / "rtl-comparison.json").read_text())
assert comparison["status"] == "COMPLETE" and comparison["delta_revised_minus_original"]
assert comparison["configuration"]["policy"] == {"clockgate_min_ff": 4, "abc_sizing": False}
print("RTL-first regression PASS")
PYCODE
