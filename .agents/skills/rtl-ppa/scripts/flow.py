#!/usr/bin/env python3
"""Run RTL simulation, formal verification, and ASAP7 synthesis and STA."""
import argparse
from collections import Counter
from fnmatch import fnmatchcase
import time
from arithmetic import ADDERS, MULTIPLIERS, inventory, check_booth
from memory import report as memory_report
from critical import coarse_registers, module as json_module
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile

from asap7 import (
    ABC_SIZING_EXCLUSIONS, VT_TAGS,
    DEFAULT_TRACK as ASAP7_DEFAULT_TRACK,
    TRACKS as ASAP7_TRACKS, VTS as ASAP7_VTS, adder_map, install_asap7, prepare_liberty, tt_libs,
)
from toolchain import (
    OPENSTA_VERSION, check_abc, check_opensta, check_yosys, install as install_toolchain,
    supported_platform, unpack_opensta,
)


def input_file(value):
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"file not found: {path}")
    return path


def module_name(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise argparse.ArgumentTypeError("expected a simple top module identifier")
    return value


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def nonnegative_float(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("expected a finite, nonnegative number")
    return number


def cell_name(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise argparse.ArgumentTypeError("expected a simple Liberty cell name")
    return value


def tool(*names):
    for name in names:
        executable = shutil.which(name)
        if executable:
            return executable
    raise ValueError(f"tool not found: {' or '.join(names)}. Check PATH and tool environment.")


def run(command, log, timeout, env=None):
    with log.open("w", encoding="utf-8") as stream:
        print(shlex.join(map(str, command)), file=stream, flush=True)
        result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError(f"tool exited with {result.returncode}; see {log}")
    print(log)


def require_output(path):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"expected nonempty output: {path}")


def list_libs(args):
    root = Path(args.pdk_root).expanduser() if args.pdk_root else None
    if root is None:
        raise ValueError("set PDK_ROOT or pass --pdk-root")
    for lib in tt_libs(root, args.vt, args.track):
        require_output(lib)
        print(lib.resolve())


def simulate(args, out):
    executable = out / "sim.vvp"
    compiler = [tool("iverilog"), "-g2012", "-Wall", "-s", args.top, "-o", executable]
    runtime = [tool("vvp"), executable, *args.plusarg]
    for directory in args.incdir:
        compiler.extend(["-I", directory])
    for define in args.define:
        compiler.append(f"-D{define}")
    for filelist in args.filelist:
        compiler.extend(["-f", filelist])
    run(compiler + args.sources, out / "compile.log", args.timeout)
    require_output(executable)
    log = out / "sim.log"
    run(runtime, log, args.timeout)
    if args.expect:
        with log.open(encoding="utf-8", errors="replace") as stream:
            next(stream)
            if not any(line.rstrip("\n") == args.expect for line in stream):
                raise ValueError(f"testbench did not emit line {args.expect!r}; see {log}")


def yosys_path(path):
    value = str(path)
    if any(char in value for char in '"\\\r\n;'):
        raise ValueError(f"unsupported character in a Yosys script path: {value!r}")
    return f'"{value}"'


def yosys_read_verilog(args, *, formal=False):
    for path in args.incdir:
        if not re.fullmatch(r"[A-Za-z0-9_./+@-]+", str(path)):
            raise ValueError(f"use a simple include path or a project Yosys script: {path!r}")
    includes = " ".join(f"-I{path}" for path in args.incdir)
    for define in args.define:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(=[A-Za-z0-9_+.=-]+)?", define):
            raise ValueError(f"use a simple -D macro or an explicit project Yosys script: {define!r}")
    defines = " ".join(f"-D{define}" for define in args.define)
    sources = " ".join(map(yosys_path, args.sources))
    flags = ["-sv"]
    if formal:
        flags.append("-formal")
    flags.extend(part for part in (includes, defines, sources) if part)
    return "read_verilog " + " ".join(flags)


def synthesize(args, out):
    yosys = Path(os.path.abspath(tool("yosys")))
    check_yosys(yosys, args.timeout, log=out / "version.log")
    abc = yosys.with_name("yosys-abc")
    if not shutil.which(str(abc)):
        abc = yosys.resolve().with_name("yosys-abc")
    if not shutil.which(str(abc)):
        raise ValueError(f"cannot find yosys-abc beside {yosys}. Load the updated toolchain's activate.sh.")
    env = os.environ.copy()
    env["PATH"] = f"{abc.parent}{os.pathsep}{env.get('PATH', '')}"
    check_abc(abc, args.timeout, log=out / "abc-version.log", env=env)
    libraries = prepare_liberty(args.lib, out)
    libs = [yosys_path(path) for path in libraries]
    lib_options = " ".join(f"-liberty {lib}" for lib in libs)
    script = out / "synth.ys"
    area = out / "area.rpt"
    netlist = out / "mapped.v"
    json_netlist = out / "mapped.json"
    library_inventory = out / "liberty-cells.json"
    delay = f" -D {args.abc_delay_ps}" if args.abc_delay_ps else ""
    audit = json.loads((out / "liberty-audit.json").read_text(encoding="utf-8"))
    dont_use = [*args.dont_use, *(cell for lib in audit["libraries"]
                                  for cell in lib.get("mapping_exclusions", []))]
    exclusions = "".join(f" -dont_use {name}" for name in dict.fromkeys(dont_use))
    abc_options = lib_options + delay + exclusions
    if args.abc_driver:
        constraints = out / "abc.constr"
        constraints.write_text(f"set_driving_cell {args.abc_driver}\nset_load {args.abc_load_ff:g}\n",
                               encoding="utf-8")
        abc_options += f" -constr {yosys_path(constraints)}"
        if args.abc_sizing and any(lib.name.startswith("asap7sc6t_") for lib in libraries):
            abc_options += "".join(f" -dont_use {name}" for name in ABC_SIZING_EXCLUSIONS)
    if args.abc_strategy != "default" or args.abc_driver:
        abc_script = out / "abc.strategy"
        if args.abc_strategy == "area":
            commands = ["strash", "&get -n", "&dch -f", "&nf -a", "&put"]
        elif args.abc_strategy == "speed":
            commands = ["strash", "&get -n", "&st", "&syn2", "&if -g -K 6",
                        "&synch2", f"&nf{delay}", "&put"]
        else:
            commands = ["strash", "&get -n", "&dch -f", f"&nf{delay}", "&put"]
        if args.abc_sizing:
            commands.extend(("buffer", f"upsize{delay}", f"dnsize{delay}", "stime -p"))
        abc_script.write_text("\n".join(commands) + "\n", encoding="utf-8")
        abc_options += f" -script {yosys_path(abc_script)}"

    synth = f"synth -top {args.top} -flatten -noabc"
    sequential_options = lib_options
    if args.asap7_primary_vt:
        primary = [lib for lib in libraries if re.fullmatch(
            rf"asap7sc(?:6t|7p5t)_SEQ_{args.asap7_primary_vt}_TT_nldm_.*\.lib", lib.name)]
        if len(primary) != 1:
            raise ValueError(f"expected one ASAP7 {args.asap7_primary_vt} TT SEQ Liberty")
        sequential_options = f"-liberty {yosys_path(primary[0])}"
    if args.abc_driver:
        # ABC's driver must come from the same set supplied to the mapper.
        if not any(re.search(rf"\bcell\s*\(\s*[\"]?{re.escape(args.abc_driver)}[\"]?\s*\)",
                             lib.read_text(encoding="utf-8", errors="replace")) for lib in libraries):
            raise ValueError(f"ABC driving cell {args.abc_driver} not found in selected Liberty files")
    if args.arith_tree:
        synth += " -arith_tree"
    experimental = args.adder_arch != "default" or args.mul_arch != "default"
    if args.adder_arch not in ("default", "brent-kung"):
        synth += f" -extra-map +/choices/{args.adder_arch}.v"
    before_synth = []
    if args.mul_arch.startswith("booth"):
        probe = out / "arithmetic-input.json"
        run([yosys, "-p", f"{yosys_read_verilog(args)}; hierarchy -check -top {args.top}; "
             f"proc; flatten; opt; write_json {yosys_path(probe)}"],
            out / "arithmetic-input.log", args.timeout, env)
        cells, operators_before = inventory(probe, args.top)
        check_booth(cells, operators_before, args.mul_arch)
        if args.mul_arch == "booth":
            synth += " -booth"
        else:
            before_synth = ["proc", "flatten", "opt", "booth -lowpower"]
    coarse = out / "coarse.json"
    synth_steps = [f"{synth} -run begin:fine", f"write_json {yosys_path(coarse)}"]
    if args.local_adder or args.local_booth:
        cell, architecture = args.local_adder or (args.local_booth, "booth")
        selection = f"{args.top}/c:{cell}"
        kind = "$macc_v2" if args.local_booth else "$alu"
        mapping = ("booth" if args.local_booth else
                   f"techmap -map +/techmap.v -map +/choices/{architecture}.v")
        target = f"{selection} t:{kind} %i"
        synth_steps.extend((f"select -assert-count 1 {target}", f"{mapping} {target}",
                            f"select -assert-none {target}"))
    synth_steps.append(f"{synth} -run fine:")
    if args.asap7_adders:
        mapper = adder_map(libraries, args.asap7_primary_vt or "RVT", out)
        synth_steps.extend(("opt -purge", "extract_fa", f"techmap -map {yosys_path(mapper)}",
                            "techmap", "opt -fast -purge"))
    clockgate_min_ff = args.clockgate_min_ff
    if not args.no_clockgate and clockgate_min_ff is None and any(
            re.match(r"asap7sc(?:6t|7p5t)_SEQ_", lib.name) for lib in libraries):
        clockgate_min_ff = 4
    if clockgate_min_ff is not None:
        synth_steps.append(f"clockgate {sequential_options}{exclusions} -min_net_size {clockgate_min_ff}")
    (out / "synthesis-policy.json").write_text(json.dumps(
        {"clockgate_min_ff": clockgate_min_ff, "abc_sizing": args.abc_sizing}, indent=2) + "\n")
    frontend = [*(f"read_liberty -lib {lib}" for lib in libs),
                yosys_read_verilog(args), f"hierarchy -check -top {args.top}", *before_synth]
    if args.reject_large_memory:
        guard = out / "memory-guard.ys"
        guard.write_text("\n".join([*frontend, *synth_steps[:2]]) + "\n")
        run([yosys, "-s", guard], out / "memory-guard.log", args.timeout, env)
        if any(obj["large"] for obj in memory_report(coarse, out, args.large_memory_bits)["objects"]):
            raise ValueError(f"large memory would be lowered to logic; see {out / 'memory.rpt'}")
    pre_abc = out / "pre-abc.json"
    area_begin = "RTL_PPA_FLOW_AREA_BEGIN"
    area_end = "RTL_PPA_FLOW_AREA_END"
    script.write_text("\n".join([
        *(f"read_liberty -lib {lib}" for lib in libs),
        f"write_json {yosys_path(library_inventory)}",
        yosys_read_verilog(args),
        f"hierarchy -check -top {args.top}",
        *before_synth,
        *synth_steps,
        f"dfflibmap {sequential_options}{exclusions}",
        "design -save rtl_ppa_pre_abc",
        f"abc -exe yosys-abc {abc_options}",
        "clean",
        "delete t:$scopeinfo",
        "check -assert -mapped",
        "select -assert-none t:$*",
        f"log {area_begin}",
        f"stat {lib_options}",
        f"log {area_end}",
        f"write_verilog -v -noattr -noexpr {yosys_path(netlist)}",
        f"write_json {yosys_path(json_netlist)}",
        "design -load rtl_ppa_pre_abc",
        f"write_json {yosys_path(pre_abc)}",
        "",
    ]), encoding="utf-8")
    log = out / "synth.log"
    try:
        run([yosys, "-s", script], log, args.timeout, env)
    finally:
        if coarse.is_file():
            memory_report(coarse, out, args.large_memory_bits)
    registers = coarse_registers(json_module(coarse, args.top), json_module(pre_abc, args.top))
    pre_abc.unlink()
    _, operators = inventory(coarse, args.top)
    trace = log.read_text(encoding="utf-8", errors="replace")
    # The Verilog backend's naming table preserves native ABC ordering and area/timing.
    verilog_names = dict(re.findall(r"(?m)^  renaming `(.+)' to `(.+)'\.$", trace))
    (out / "register-map.json").write_text(json.dumps(
        {verilog_names.get(name, name): bits for name, bits in registers.items()}, indent=2) + "\n")
    adder = args.adder_arch if args.adder_arch != "default" else "brent-kung"
    adder_used = bool(re.search(r"Using template .*lcu_" + adder.replace("-", "_") + r"\b", trace))
    booth_count = len(re.findall(r"(?im)^Mapping cell .* to .*Booth multiplier", trace))
    if args.local_adder and not re.search(
            r"Using template .*lcu_" + args.local_adder[1].replace("-", "_") + r"\b", trace):
        raise ValueError(f"selected local prefix template was not used; see {log}")
    booth_used = booth_count > 0
    (out / "arithmetic.json").write_text(json.dumps({
        "requested_adder": args.adder_arch, "requested_multiplier": args.mul_arch,
        "local_adder": args.local_adder, "local_booth": args.local_booth,
        "observed_prefix_template": adder if adder_used else None,
        "booth_log_evidence": booth_used, "arith_tree": args.arith_tree,
        "arith_tree_rewrites": len(re.findall(r" -> \d+ \$fa \+ 1 \$add \(", trace)),
        "native_fa_ha": args.asap7_adders, "coarse_operators": operators,
    }, indent=2) + "\n")
    if experimental and args.adder_arch != "default" and not adder_used:
        raise ValueError(f"{adder}: no matching carry template used; see {log}")
    if args.local_booth and booth_count != 1:
        raise ValueError(f"expected exactly one Booth-mapped multiplier; see {log}")
    if args.mul_arch.startswith("booth") and booth_count != sum(op["type"] == "$mul" for op in operators_before):
        raise ValueError(f"Booth did not map every eligible input multiplier; see {log}")
    # Yosys versions differ in how tee handles quoted filenames.
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if line.strip() == area_begin:
                break
        else:
            raise ValueError(f"missing area report in {log}")
        report = []
        for line in stream:
            if line.strip() == area_end:
                break
            report.append(line)
        else:
            raise ValueError(f"incomplete area report in {log}")
    area.write_text("".join(report).strip() + "\n", encoding="utf-8")
    for path in (area, netlist, json_netlist):
        require_output(path)
    write_mapping_report(args.top, json_netlist, library_inventory, out)
    library_inventory.unlink()
    if dont_use:
        report = json.loads((out / "mapping.json").read_text())
        banned = [name for name in report["cell_counts"]
                  if any(fnmatchcase(name, pattern) for pattern in dont_use)]
        if banned:
            raise ValueError(f"excluded cells present in the final netlist: {', '.join(banned)}")
    if args.functional_models:
        model_script = out / "functional-models.ys"
        models = out / "cells.functional.v"
        commands = [f"read_liberty -ignore_miss_func -ignore_miss_dir -ignore_miss_data_latch {lib}"
                    for lib in libs]
        commands.append(f"write_verilog -noattr {yosys_path(models)}")
        model_script.write_text("\n".join(commands) + "\n", encoding="utf-8")
        run([yosys, "-s", model_script], out / "functional-models.log", args.timeout)
        require_output(models)


def write_mapping_report(top, netlist, inventory, out):
    cells = json.loads(netlist.read_text(encoding="utf-8"))["modules"][top]["cells"]
    library_cells = json.loads(inventory.read_text(encoding="utf-8"))["modules"]
    counts = Counter(cell["type"] for cell in cells.values())
    unmapped = {name: count for name, count in counts.items() if name not in library_cells}
    total = sum(counts.values())
    mapped = total - sum(unmapped.values())
    vt_counts = Counter()
    vt_names = {tag: vt for vt, tag in VT_TAGS.items()}
    for name, count in counts.items():
        vt = re.search(r"_ASAP7_(?:6t|75t)_(R|L|SL)$", name)
        if vt:
            vt_counts[vt_names[vt[1]]] += count
    native = [cell for cell in cells.values() if re.match(r"^(FAx|HAx).*_ASAP7_", cell["type"])]
    inverted_outputs = {bit for cell in native for pin in ("CON", "SN")
                        for bit in cell["connections"].get(pin, []) if isinstance(bit, int)}
    native_constants = sum(any(isinstance(bit, str) for pin in ("A", "B", "CI")
                               for bit in cell["connections"].get(pin, [])) for cell in native)
    inverter_consumers = sum(cell["type"].startswith("INV") and
                             any(bit in inverted_outputs for bit in cell["connections"].get("A", []))
                             for cell in cells.values())
    report = {
        "native_adders": {"instances": len(native), "constant_data_inputs": native_constants,
                          "direct_inv_consumers": inverter_consumers},
        "total_instances": total,
        "liberty_mapped_instances": mapped,
        "coverage_percent": 100 * mapped / total if total else None,
        "cell_counts": dict(sorted(counts.items())),
        "non_liberty_cell_counts": dict(sorted(unmapped.items())),
        "asap7_vt_counts": dict(sorted(vt_counts.items())),
    }
    (out / "mapping.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def verify_formal(args, out):
    yosys = tool("yosys")
    check_yosys(yosys, args.timeout, log=out / "version.log")
    script = out / "formal.ys"
    trace = yosys_path(out / "counterexample.vcd")
    timing = f"-seq {args.depth}"
    if args.mode == "prove":
        timing = f"-seq 1 -tempinduct -maxsteps {args.depth}"
    script.write_text("\n".join([
        yosys_read_verilog(args, formal=True),
        f"prep -top {args.top} -flatten",
        "chformal -lower",
        "delete t:$scopeinfo",
        "check -assert",
        f"select -module {args.top}",
        "select -assert-any t:$assert",
        "select -assert-none t:$check t:$cover t:$live t:$fair t:$print",
        f"sat {timing} -set-assumes -prove-asserts -verify"
        f" -show-ports -show-regs -dump_vcd {trace}",
        "",
    ]), encoding="utf-8")
    log = out / "formal.log"
    run([yosys, "-s", script], log, args.timeout)
    if args.mode == "bmc":
        print(f"BMC PASS within {args.depth} steps")
    else:
        with log.open(encoding="utf-8", errors="replace") as stream:
            if not any(line.strip() == "Induction step proven: SUCCESS!" for line in stream):
                raise ValueError(f"induction proof not confirmed; see {log}")
        print(f"Induction proof PASS (maximum induction length: {args.depth})")


def sta_section(log_text, name, log):
    begin = f"RTL_PPA_FLOW_BEGIN_{name}"
    end = f"RTL_PPA_FLOW_END_{name}"
    lines = log_text.splitlines()
    try:
        first = lines.index(begin) + 1
        last = lines.index(end, first)
    except ValueError as error:
        raise ValueError(f"missing {name.lower()} report in {log}") from error
    return "\n".join(lines[first:last]).strip() + "\n"


def validate_power_total(report, log):
    total = next((line.split()[1:5] for line in report.splitlines()
                  if re.match(r"^\s*Total\s+", line)), [])
    try:
        values = [float(value) for value in total]
    except ValueError as error:
        raise ValueError(f"invalid Total power row in {log}") from error
    if len(values) != 4 or not all(math.isfinite(value) for value in values):
        raise ValueError(f"missing or non-finite Total power in {log}")


def analyze(args, out):
    power_only = args.step == "power"
    activity = args.activity_vcd or args.activity_saif
    executable = args.sta_bin
    if executable is None and supported_platform():
        executable = out / "opensta-runtime" / "sta"
        unpack_opensta(executable)
    if executable is None:
        executable = tool("sta", "opensta")
    check_opensta(executable, args.timeout, log=out / "version.log")

    activity_kind = "vcd" if args.activity_vcd else "saif" if args.activity_saif else ""
    variables = {
        "RTL_PPA_FLOW_LIB_COUNT": len(args.lib),
        "RTL_PPA_FLOW_REPORT_DIR": out,
        "RTL_PPA_FLOW_NETLIST": args.netlist,
        "RTL_PPA_FLOW_SDC": args.sdc,
        "RTL_PPA_FLOW_TOP": args.top,
        "RTL_PPA_FLOW_SPEF": args.spef,
        "RTL_PPA_FLOW_ACTIVITY": activity,
        "RTL_PPA_FLOW_ACTIVITY_KIND": activity_kind,
        "RTL_PPA_FLOW_POWER_ONLY": int(power_only),
        "RTL_PPA_FLOW_SCOPE": args.scope,
        "RTL_PPA_FLOW_POWER": int(power_only or args.power or activity is not None),
    }
    libraries = prepare_liberty(args.lib, out)
    variables.update({f"RTL_PPA_FLOW_LIB_{index}": path for index, path in enumerate(libraries)})
    env = os.environ.copy()
    env.update({key: str(value) if value is not None else "" for key, value in variables.items()})
    template = Path(__file__).with_name("sta.tcl")
    script = out / "sta.tcl"
    shutil.copyfile(template, script)
    log = out / "sta.log"
    run([executable, "-no_init", "-exit", script], log, args.timeout, env)
    log_text = log.read_text(encoding="utf-8", errors="replace")
    if "RTL_PPA_FLOW_STA_COMPLETE" not in log_text.splitlines():
        raise ValueError(f"OpenSTA did not complete the report script; see {log}")
    if power_only:
        coverage = sta_section(log_text, "ACTIVITY", log)
        (out / "activity.rpt").write_text(coverage, encoding="utf-8")
        if args.spef:
            parasitics = sta_section(log_text, "PARASITICS", log)
            (out / "parasitics.rpt").write_text(parasitics, encoding="utf-8")
        annotated = re.search(rf"(?im)^\s*{activity_kind}\s+(\d+)\s*$", coverage)
        if annotated is None:
            annotated = re.search(r"(?i)\bAnnotated\s+(\d+)\s+pin activities\b", coverage)
        if not annotated or int(annotated.group(1)) == 0:
            raise ValueError(f"no {activity_kind.upper()} activity confirmed; check DUT scope and netlist names in {out / 'activity.rpt'}")
        unannotated = re.search(r"(?im)^\s*unannotated\s+(\d+)\s*$", coverage)
        count = int(annotated[1])
        missing = int(unannotated[1]) if unannotated else None
        (out / "activity.json").write_text(json.dumps({
            "format": activity_kind, "annotated_pins": count, "unannotated_pins": missing,
            "coverage_percent": 100 * count / (count + missing) if missing is not None else None,
        }, indent=2) + "\n")
        report = sta_section(log_text, "POWER", log)
        validate_power_total(report, log)
        parasitic_note = "SPEF applied; see parasitics.rpt." if args.spef else "No SPEF interconnect parasitics."
        (out / "power.rpt").write_text(f"{parasitic_note}\n\n{report}", encoding="utf-8")
        print(out / "power.rpt")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest="step", required=True)
    libs = steps.add_parser("libs", help="list Liberty files for a selected PDK and corner")
    libs.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT"))
    libs.add_argument("--pdk", choices=["asap7"], default="asap7")
    libs.add_argument("--corner", type=str.upper, choices=["TT"], help="ASAP7 corner (TT)")
    pdk = steps.add_parser("pdk", help="install ASAP7 data in a project PDK directory")
    pdk.add_argument("--out", required=True, type=Path, help="new or matching PDK root")
    pdk.add_argument("--pdk", choices=["asap7"], default="asap7")
    pdk.add_argument("--profile", choices=["rtl"], default="rtl",
                     help="offline RTL library profile")
    for step in (pdk, libs):
        step.add_argument("--vt", action="append", type=str.upper, choices=ASAP7_VTS,
                          help="ASAP7 threshold library, repeat for mixed-Vt (default RVT)")
        step.add_argument("--track", choices=ASAP7_TRACKS,
                          help="ASAP7 standard-cell height (default 6 tracks)")
    toolchain = steps.add_parser("toolchain", help="install or check reusable Debian 13 x86-64 tools")
    toolchain.add_argument("--out", required=True, type=Path, help="new or matching toolchain root")
    sim = steps.add_parser("sim", help="compile and run a self-checking testbench")
    synth = steps.add_parser("synth", help="flatten and map synthesizable RTL")
    sta = steps.add_parser("sta", help="run single-corner timing and optional power analysis")
    power = steps.add_parser("power", help="estimate average netlist power from VCD or SAIF")
    formal = steps.add_parser("formal", help="check assertions with Yosys SAT")
    for step in (sim, synth, sta, formal, power):
        step.add_argument("--top", required=True, type=module_name)
        step.add_argument("--out", required=True, type=Path, help="new output directory")
        step.add_argument("--timeout", type=positive_int, default=300, help="seconds per tool invocation")
    for step in (sim, synth, formal):
        step.add_argument("--incdir", action="append", type=lambda value: Path(value).resolve(), default=[])
        step.add_argument("--define", action="append", default=[])
    sim.add_argument("--filelist", action="append", type=input_file, default=[])
    sim.add_argument("--plusarg", action="append", default=[])
    sim.add_argument("--expect", help="exact PASS line emitted by the testbench")
    sim.add_argument("sources", nargs="*", type=input_file)
    synth.add_argument("sources", nargs="+", type=input_file)
    synth.add_argument("--lib", action="append", required=True, type=input_file,
                      help="Liberty file, repeat for library families at the same corner")
    synth.add_argument("--adder-arch", choices=ADDERS, default="default")
    local = synth.add_mutually_exclusive_group()
    local.add_argument("--local-adder", nargs=2, metavar=("CELL", "ARCH"),
                       help="map one coarse Yosys ALU to a prefix architecture")
    local.add_argument("--local-booth", metavar="CELL", help="Booth-map one standalone coarse multiplier")
    synth.add_argument("--mul-arch", choices=MULTIPLIERS, default="default")
    synth.add_argument("--large-memory-bits", type=positive_int, default=4096)
    synth.add_argument("--reject-large-memory", action="store_true",
                       help="inspect coarse netlist and stop before memory_map if the threshold is reached")
    synth.add_argument("--dont-use", action="append", default=[])
    synth.add_argument("--abc-delay-ps", type=positive_int)
    synth.add_argument("--abc-strategy", choices=("default", "area", "speed"), default="default")
    synth.add_argument("--abc-driver", type=cell_name, help="ABC primary-input driving cell")
    synth.add_argument("--abc-load-ff", type=nonnegative_float, help="ABC primary-output load in fF")
    synth.add_argument("--arith-tree", action="store_true", help="use Yosys arithmetic tree lowering")
    synth.add_argument("--asap7-adders", action="store_true", help="extract and map native ASAP7 FA/HA cells")
    synth.add_argument("--asap7-primary-vt", choices=ASAP7_VTS,
                       help="restrict ASAP7 DFF, ICG and dedicated adder mapping to this Vt")
    gating = synth.add_mutually_exclusive_group()
    gating.add_argument("--clockgate-min-ff", type=positive_int,
                        help="minimum group size for Liberty ICG inference (ASAP7 default: 4)")
    gating.add_argument("--no-clockgate", action="store_true", help="skip automatic ASAP7 ICG inference")
    synth.add_argument("--abc-sizing", action="store_true", help="explicitly enable ABC buffer/upsize/dnsize")
    synth.add_argument("--functional-models", action="store_true",
                       help="emit zero-delay Verilog cell behavior from the selected Liberty files")
    formal.add_argument("--mode", choices=["bmc", "prove"], default="bmc",
                        help="bounded model checking (default) or temporal induction")
    formal.add_argument("--depth", type=positive_int, default=20,
                        help="BMC steps or maximum induction length (default: 20)")
    formal.add_argument("sources", nargs="+", type=input_file)
    for step in (sta, power):
        step.add_argument("--lib", action="append", required=True, type=input_file,
                          help="Liberty file, repeat for library families at the same corner")
        step.add_argument("--netlist", required=True, type=input_file)
        step.add_argument("--sdc", required=True, type=input_file)
        step.add_argument("--spef", type=input_file, help="matching extracted parasitics")
        step.add_argument("--sta-bin", type=input_file,
                          help=f"use this OpenSTA {OPENSTA_VERSION} executable")
        trace = step.add_mutually_exclusive_group(required=step is power)
        trace.add_argument("--activity-vcd", type=input_file, help="VCD trace (optionally gzip-compressed)")
        trace.add_argument("--activity-saif", type=input_file, help="SAIF trace (optionally gzip-compressed)")
        step.add_argument("--scope", required=step is power, help="DUT hierarchy such as tb/dut")
    sta.add_argument("--power", action="store_true", help="include estimates using default activity")
    power.set_defaults(power=True)
    args = parser.parse_args()

    if args.step in ("pdk", "libs"):
        args.track = args.track or ASAP7_DEFAULT_TRACK
        args.vt = list(dict.fromkeys(args.vt or ["RVT"]))
    if args.step == "sim" and not (args.sources or args.filelist):
        sim.error("supply source files or --filelist")
    if args.step == "synth" and (args.local_adder or args.local_booth):
        cell, architecture = args.local_adder or (args.local_booth, None)
        if (not re.fullmatch(r"[A-Za-z0-9_.$:]+", cell)
                or (architecture is not None and architecture not in ADDERS[2:])
                or args.adder_arch != "default" or args.mul_arch != "default" or args.arith_tree):
            synth.error("local mapping requires an exact coarse cell and is incompatible with global arithmetic overrides")
    if args.step == "synth" and any(not re.fullmatch(r"[A-Za-z0-9_*?]+", name) for name in args.dont_use):
        synth.error("--dont-use accepts simple cell names and * / ? patterns")
    if args.step == "synth" and any(lib.suffix != ".lib" for lib in args.lib):
        synth.error("use an uncompressed Liberty .lib file")
    if args.step == "synth" and bool(args.abc_driver) != (args.abc_load_ff is not None):
        synth.error("supply --abc-driver and --abc-load-ff together")
    if args.step == "synth" and args.abc_sizing and args.abc_driver is None:
        synth.error("--abc-sizing requires ABC driver and load")
    if args.step == "synth" and args.abc_strategy == "area" and (args.abc_delay_ps or args.abc_driver):
        synth.error("--abc-strategy area is incompatible with ABC delay and driver/load constraints")
    if args.step == "synth" and args.abc_strategy == "speed" and not args.abc_delay_ps:
        synth.error("--abc-strategy speed requires --abc-delay-ps")
    if args.step == "sta" and bool(args.activity_vcd or args.activity_saif) != bool(args.scope):
        sta.error("supply --scope together with --activity-vcd or --activity-saif")

    try:
        if args.step == "toolchain":
            install_toolchain(args.out)
            return 0
        if args.step == "pdk":
            install_asap7(args.out, args.vt, args.track)
            return 0
        if args.step == "libs":
            list_libs(args)
            return 0
        out = args.out.expanduser().resolve()
        out.mkdir(parents=True, exist_ok=False)
        # Retain the run inputs for comparisons and reproducibility.
        revision = subprocess.run(["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"],
                                  capture_output=True, text=True)
        record = {"cwd": str(Path.cwd()), "args": vars(args).copy(), "command": sys.argv,
                  "skill_commit": revision.stdout.strip() or None, "input_sha256": {}}
        for path in [*getattr(args, "sources", []), getattr(args, "sdc", None),
                     getattr(args, "netlist", None), getattr(args, "activity_vcd", None),
                     getattr(args, "activity_saif", None), getattr(args, "spef", None)]:
            if path is not None:
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                record["input_sha256"][str(path)] = digest.hexdigest()
        if args.step in ("synth", "sta", "power"):
            digests = {}
            for library in args.lib:
                with library.open("rb") as source:
                    digest = hashlib.sha256()
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(block)
                digests[str(library)] = digest.hexdigest()
            if len(args.lib) == 1:
                record["args"]["lib"] = args.lib[0]
                record["lib_sha256"] = next(iter(digests.values()))
            else:
                record["lib_sha256_by_file"] = digests
        (out / "inputs.json").write_text(json.dumps(record, default=str, indent=2) + "\n", encoding="utf-8")
        actions = {"sim": simulate, "synth": synthesize, "sta": analyze, "power": analyze, "formal": verify_formal}
        started = time.monotonic()
        try:
            actions[args.step](args, out)
        finally:
            (out / "runtime.json").write_text(json.dumps({"seconds": time.monotonic() - started}) + "\n")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
