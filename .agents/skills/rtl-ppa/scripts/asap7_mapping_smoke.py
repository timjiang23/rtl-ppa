#!/usr/bin/env python3
"""Check ASAP7 RVT FA/HA, clock gating and DFF mapping on both tracks."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.expanduser().resolve()
    scripts = Path(__file__).resolve().parent
    assets = scripts.parent / "assets" / "asap7-mapping"
    try:
        subprocess.run([sys.executable, scripts / "asap7_compare.py", "--top", "mapping_demo",
                        "--sdc", assets / "demo.sdc", "--asap7-adders", "--clockgate-min-ff", "2",
                        "--functional-models",
                        "--out", out, assets / "dut.v"], check=True)
        results = json.loads((out / "comparison.json").read_text(encoding="utf-8"))
        for track, result in results.items():
            root = out / f"track-{track}"
            coverage = result["mapping"]
            counts = coverage["cell_counts"]
            for prefix, minimum in (("FA", 1), ("HA", 1), ("ICG", 1), ("DFF", 16)):
                if sum(count for name, count in counts.items() if name.startswith(prefix)) < minimum:
                    raise ValueError(f"ASAP7 {track}-track: expected {minimum} or more {prefix} cells")
            if coverage["coverage_percent"] != 100 or len(result["timing_in_sdc_units"]) != 6:
                raise ValueError(f"ASAP7 {track}-track: incomplete mapping or timing report")
            subprocess.run([sys.executable, scripts / "flow.py", "sim", "--top", "tb_mapping",
                            "--expect", "PASS", "--out", root / "gate-sim",
                            root / "synth" / "cells.functional.v", assets / "icg.v",
                            root / "synth" / "mapped.v", assets / "tb.sv"], check=True)
        print(f"ASAP7 mapping smoke test PASS: {out}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
