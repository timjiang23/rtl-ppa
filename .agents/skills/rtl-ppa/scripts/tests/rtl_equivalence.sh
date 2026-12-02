#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    echo "usage: bash rtl_equivalence.sh NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi
skill="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
bench="$skill/assets/p0-bench"
out="$1"
mkdir -- "$out"
python3 "$skill/scripts/equivalence.py" --top prefix_odd \
    --gold "$bench/datapath.v" --revised "$bench/revised.v" --out "$out/comb"
python3 "$skill/scripts/equivalence.py" --top register_reset \
    --gold "$bench/datapath.v" --revised "$bench/revised.v" --out "$out/seq" \
    --cycles 8 --clock clk --reset rst
python3 "$skill/scripts/flow.py" formal --top latency_miter --mode bmc --depth 8 \
    --out "$out/latency-aligned" "$bench/latency_miter.sv"

frontier="$skill/assets/frontier-bench"
sed 's/^module add64(/module revised_add64(/' "$frontier/add_revised.sv" > "$out/revised_add64.sv"
python3 "$skill/scripts/flow.py" formal --top miter --mode prove --depth 6 \
    --out "$out/frontier-add" "$frontier/datapath.sv" "$out/revised_add64.sv" "$frontier/add_miter.sv"
