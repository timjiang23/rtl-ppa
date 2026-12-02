#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 ]]; then
  echo "usage: bash frontier.sh NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi

skill="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
bench="$skill/assets/frontier-bench"
out="$(realpath -m "$1")"
mkdir -- "$out"
flow=(python3 "$skill/scripts/flow.py")
sweep=(python3 "$skill/scripts/sweep.py" --sdc "$bench/clock.sdc")
tops=(add64 mul24 mul32 mac24 dot8 sum4)

for top in "${tops[@]}"; do
  "${flow[@]}" sim --top tb --define "TEST_${top^^}" --expect PASS --out "$out/rtl-$top" \
    "$bench/datapath.sv" "$bench/tb.sv"
done
"${flow[@]}" sim --top tb --define TEST_ADD64 --expect PASS --out "$out/rtl-revised" \
  "$bench/add_revised.sv" "$bench/tb.sv"

run_track() {
  local track="$1" top macro run output candidate lib paths
  local -a libraries activity
  for top in "${tops[@]}"; do
    run="$out/$track-$top"
    "${sweep[@]}" --profile explore --delay-ps 750 --track "$track" \
      --top "$top" --out "$run" "$bench/datapath.sv"
    if [[ "$top" == add64 ]]; then
      paths="$("${flow[@]}" libs --track "$track" --pdk-root "$run/pdk/$track")"
      libraries=()
      while IFS= read -r lib; do libraries+=(--lib "$lib"); done <<< "$paths"
      "${flow[@]}" synth --functional-models --top add64 "${libraries[@]}" \
        --out "$out/$track-model" "$bench/datapath.sv"
    fi
    macro="TEST_${top^^}"
    for output in "$run"/baseline/* "$run"/candidates/*; do
      candidate="$(basename "$output")"
      activity=()
      if [[ "$top" == add64 ]]; then activity=(--plusarg "+vcd=$output/trace.vcd"); fi
      "${flow[@]}" sim --top tb --define "$macro" --expect PASS --out "$output/gate-sim" \
        "${activity[@]}" "$out/$track-model/cells.functional.v" "$output/synth/mapped.v" "$bench/tb.sv"
      printf '%s %s %s PASS\n' "$track" "$top" "$candidate"
    done
  done
}

run_track 6 > "$out/track-6.log" 2>&1 &
first=$!
run_track 7.5 > "$out/track-7.5.log" 2>&1 &
second=$!
status=0
wait "$first" || status=1
wait "$second" || status=1
if [[ "$status" != 0 ]]; then
  tail -30 "$out"/track-*.log >&2
  exit "$status"
fi

python3 - "$out" <<'PY'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
for track in ("6", "7.5"):
    for top in ("add64", "mul24", "mul32", "mac24", "dot8", "sum4"):
        run = root / f"{track}-{top}"
        rows = json.loads((run / "summary.json").read_text())
        ranking = json.loads((run / "pareto.json").read_text())[track]
        assert 2 <= len(rows) <= 8
        assert all(row["status"] == "COMPLETE" and row["coverage_percent"] == 100
                   and row["liberty_audit_ok"] and row["constraints_complete"] for row in rows), (track, top, rows)
        assert rows[0]["critical_operator_path"]["kind"] == "register-to-register", (track, top, rows[0])
        assert ranking["front"] and ranking["best_effort"]
        names = {row["candidate"] for row in rows}
        if top == "add64":
            assert f"local-han-carlson-{track}" in names
            report = (run / "candidates" / f"local-han-carlson-{track}" / "synth" / "synth.log").read_text()
            assert "lcu_han_carlson" in report and "lcu_brent_kung" in report
        if top in ("mul24", "mul32"):
            assert f"local-booth-{track}" in names
        if top in ("mac24", "dot8"):
            assert f"local-booth-{track}" not in names and f"arith-tree-{track}" not in names
        if top == "sum4":
            assert f"arith-tree-{track}" in names
            log = (run / "candidates" / f"arith-tree-{track}" / "synth" / "synth.log").read_text()
            assert " $fa + 1 $add (4 operands" in log
print("Dual-track frontier regression PASS")
PY
