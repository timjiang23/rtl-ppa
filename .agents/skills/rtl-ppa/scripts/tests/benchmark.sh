#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  echo "usage: bash benchmark.sh NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi

skill="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
bench="$skill/assets/p0-bench"
flow="$skill/scripts/flow.py"
out="$1"
mkdir -- "$out"

python3 "$flow" sim --top tb --out "$out/rtl" --expect PASS "$bench/datapath.v" "$bench/tb.sv"
python3 "$skill/scripts/asap7_compare.py" --top datapath --adder-arch sklansky --asap7-adders \
  --functional-models --sdc "$bench/virtual.sdc" --out "$out/datapath" "$bench/datapath.v"

for track in 6 7.5; do
  run="$out/datapath/track-$track"
  python3 "$flow" sim --top tb --out "$run/gate-sim" --expect PASS \
    "$run/synth/cells.functional.v" "$run/synth/mapped.v" "$bench/tb.sv"
  paths="$(python3 "$flow" libs --track "$track" --pdk-root "$run/pdk")"
  mapfile -t libraries <<< "$paths"
  options=()
  for lib in "${libraries[@]}"; do options+=(--lib "$lib"); done
  for target in multiplier unsigned_multiplier; do
    mode=booth
    if [[ "$target" == multiplier ]]; then mode=booth-lowpower; fi
    candidate="$run/$mode"
    python3 "$flow" synth --top "$target" --mul-arch "$mode" --functional-models \
      --out "$candidate" "${options[@]}" "$bench/datapath.v"
    python3 "$skill/scripts/equivalence.py" --top "$target" --gold "$bench/datapath.v" \
      --gate "$candidate/mapped.v" --models "$candidate/cells.functional.v" --out "$candidate/equiv"
  done
  reset_run="$run/reset"
  python3 "$flow" synth --top register_reset --functional-models --out "$reset_run"     "${options[@]}" "$bench/datapath.v"
  python3 "$skill/scripts/equivalence.py" --top register_reset --gold "$bench/datapath.v" \
    --gate "$reset_run/mapped.v" --models "$reset_run/cells.functional.v" \
    --clock clk --reset rst --cycles 8 --out "$reset_run/equiv"
  memory_run="$run/memory"
  if python3 "$flow" synth --top register_array --reject-large-memory --large-memory-bits 32 \
       --out "$memory_run" "${options[@]}" "$bench/datapath.v"; then
    echo "expected memory guard to stop synthesis" >&2
    exit 1
  fi
  test ! -e "$memory_run/mapped.v"
  python3 - "$memory_run/memory.json" <<'PYCODE'
import json
import sys

with open(sys.argv[1]) as stream:
    report = json.load(stream)
assert report["memory_count"] == 1 and report["total_bits"] == 64
assert report["objects"][0]["large"]
PYCODE
done

python3 "$skill/scripts/asap7_mapping_smoke.py" --out "$out/mapping-smoke"
python3 "$skill/scripts/power_smoke.py" --out "$out/power-smoke"
