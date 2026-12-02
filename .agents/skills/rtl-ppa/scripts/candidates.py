"""Select a bounded set of synthesis experiments from the baseline's timing cone."""
import json
import re

from arithmetic import inventory

LIMITS = {"normal": 1, "focused": 4, "explore": 8}


def critical_signal(row):
    match = re.search(r"(?m)^Endpoint:\s+(\S+)\s+\(output port\b", row.get("critical_path") or "")
    return re.sub(r"\[\d+\]$", "", match[1]).lstrip("\\") if match else None


def cone(module, signal):
    net = module["netnames"].get(signal)
    if not net:
        return set()
    cells = module["cells"]
    drivers = {}
    for name, cell in cells.items():
        for pin, direction in cell["port_directions"].items():
            if direction == "output":
                drivers.update((bit, name) for bit in cell["connections"][pin] if isinstance(bit, int))
    frontier = list(net["bits"])
    seen = set()
    while frontier:
        name = drivers.get(frontier.pop())
        if name is None or name in seen:
            continue
        seen.add(name)
        cell = cells[name]
        if re.search(r"ff|latch|mem", cell["type"], re.I):
            continue
        for pin, direction in cell["port_directions"].items():
            if direction == "input":
                frontier.extend(cell["connections"][pin])
    return seen


def choose(snapshot, top, row, profile, objective, delay, constrained, signal=None):
    target = signal or critical_signal(row)
    _, operators = inventory(snapshot, top)
    module = json.loads(snapshot.read_text())["modules"][top]
    if signal and signal not in module["netnames"]:
        raise ValueError(f"critical signal {signal!r} not found in the baseline coarse netlist")
    names = cone(module, target)
    related = [op for op in operators if op["name"] in names]
    candidates = []

    def add(name, options, reason):
        candidates.append((name, options, reason))

    if objective == "timing" and delay:
        add("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)], "setup/hold target")
    if not constrained:
        add("area", ["--abc-strategy", "area"], "area objective or alternate ABC mapping")
    if objective != "timing" and delay:
        add("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)], "timing trade-off")

    if any(op["type"] in ("$alu", "$lcu") and op["parameters"].get("Y_WIDTH", 0) >= 8
           for op in related):
        for arch in (("han-carlson",) if profile == "focused" else ("han-carlson", "kogge-stone", "sklansky")):
            add(arch, ["--adder-arch", arch], f"{target}: wide carry logic")
    products = [op for op in operators if op["type"] == "$macc_v2"]
    if any(op in related for op in products):
        def fused(op):
            return op["parameters"].get("NPRODUCTS") != 1 or op["parameters"].get("NADDENDS") != 0

        if any(fused(op) for op in products if op in related):
            add("arith-tree", ["--arith-tree"], f"{target}: fused or multi-operand arithmetic")
        else:
            eligible = [op for op in products if not fused(op) and
                        min(op["parameters"].get("A_WIDTHS", 0), op["parameters"].get("B_WIDTHS", 0)) >= 4
                        and op["parameters"].get("Y_WIDTH", 0) >= 8]
            if products == eligible:
                add("booth", ["--mul-arch", "booth"], f"{target}: standalone multiplication")
        if profile == "explore":
            add("native-fa-ha", ["--asap7-adders"], f"{target}: late FA/HA technology mapping")
    return target, candidates[:LIMITS[profile] - 1]
