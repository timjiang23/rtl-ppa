#!/usr/bin/env python3
"""Smoke-test the default ASAP7 power flow with matching VCD, SAIF and SPEF."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

from toolchain import OPENSTA_VERSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new smoke-test directory")
    parser.add_argument("--sta-bin", type=Path, help=f"use this OpenSTA {OPENSTA_VERSION} executable")
    args = parser.parse_args()
    out = args.out.expanduser().resolve()
    script = Path(__file__).resolve().with_name("flow.py")
    assets = script.parents[1] / "assets"
    demo = assets / "power-smoke"

    def execute(*options, **kwargs):
        return subprocess.run([sys.executable, script, *options], check=True, text=True, **kwargs)

    try:
        out.mkdir(parents=True)
        pdk = out / "pdk"
        execute("pdk", "--out", pdk)
        result = execute("libs", "--pdk-root", pdk, stdout=subprocess.PIPE)
        libraries = [Path(line) for line in result.stdout.splitlines()]
        if len(libraries) != 6 or any("asap7sc6t_26" not in lib.parts or "_RVT_TT_" not in lib.name
                                      for lib in libraries):
            raise ValueError("the default PDK did not resolve six ASAP7 6-track RVT TT Liberty files")
        options = [
            "power", "--top", "demo", "--netlist", demo / "asap7-demo.v",
            "--sdc", assets / "demo-asap7.sdc", "--spef", demo / "asap7-demo.spef",
            "--scope", "tb/dut",
        ]
        for lib in libraries:
            options.extend(("--lib", lib))
        if args.sta_bin:
            options.extend(("--sta-bin", args.sta_bin))
        for kind in ("vcd", "saif"):
            run_dir = out / kind
            execute(*options, f"--activity-{kind}", demo / f"asap7-demo.{kind}", "--out", run_dir)
            parasitics = (run_dir / "parasitics.rpt").read_text()
            if not re.search(r"Found 0 unannotated drivers\.", parasitics):
                raise ValueError(f"SPEF leaves unannotated drivers in {run_dir}")
            report = (run_dir / "power.rpt").read_text()
            total = next((line for line in report.splitlines() if re.match(r"^\s*Total\s+", line)), None)
            if not total or float(total.split()[4]) <= 0:
                raise ValueError(f"expected positive average power in {run_dir}")
            print(f"{kind.upper()} + SPEF: {total}")
        print(f"ASAP7 power smoke test PASS: {out}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
