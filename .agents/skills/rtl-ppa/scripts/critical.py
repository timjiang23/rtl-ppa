"""Resolve OpenSTA endpoints to the coarse Yosys data cone."""
from collections import defaultdict, deque
import json
import re


def module(path, top):
    return json.loads(path.read_text())["modules"][top]


def is_register(cell):
    return bool(re.match(r"^\$(?:[as]?dff|dffe|sdffe|aldff)", cell["type"]))


def net_bits(module, name):
    if name in module["netnames"]:
        return module["netnames"][name]["bits"]
    match = re.fullmatch(r"(.+)\[(-?\d+)\]", name)
    if not match or match[1] not in module["netnames"]:
        return []
    net = module["netnames"][match[1]]
    index = int(match[2]) - net.get("offset", 0)
    if net.get("upto"):
        index = len(net["bits"]) - 1 - index
    return net["bits"][index:index + 1] if 0 <= index < len(net["bits"]) else []


def coarse_registers(coarse, mapped):
    """Join mapped DFFs to coarse Q bits via surviving named aliases."""
    coarse_q = {}
    for cell in coarse["cells"].values():
        if is_register(cell):
            coarse_q.update(zip(cell["connections"]["Q"], cell["connections"]["D"]))
    aliases = defaultdict(set)
    for name, net in coarse["netnames"].items():
        other = mapped["netnames"].get(name)
        if other and len(other["bits"]) == len(net["bits"]):
            for q, bit in zip(net["bits"], other["bits"]):
                if q in coarse_q and isinstance(bit, int):
                    aliases[bit].add(q)
    inverted = defaultdict(set)
    for cell in mapped["cells"].values():
        if cell["type"] == "$_NOT_" or cell["type"].startswith(("INV", "BUF")):
            pins = cell["connections"]
            for bit in pins.get("A", []):
                inverted[bit].update(pins.get("Y", []))
    result = {}
    for name, cell in mapped["cells"].items():
        if not cell["type"].startswith("DFF"):
            continue
        outputs = [bit for pin in ("Q", "QN") for bit in cell["connections"].get(pin, [])]
        bits = set(outputs) | {downstream for bit in outputs for downstream in inverted[bit]}
        matches = {q for bit in bits for q in aliases[bit]}
        if len(matches) == 1:
            q = next(iter(matches))
            result[name] = q, coarse_q[q]
    return result


def cone(module, roots):
    drivers = {}
    cells = module["cells"]
    for name, cell in cells.items():
        for pin, direction in cell["port_directions"].items():
            if direction == "output":
                drivers.update((bit, name) for bit in cell["connections"][pin] if isinstance(bit, int))
    frontier = deque((bit, 0) for bit in roots)
    distances = {}
    while frontier:
        bit, distance = frontier.popleft()
        name = drivers.get(bit)
        if name is None or name in distances:
            continue
        distances[name] = distance
        cell = cells[name]
        if re.search(r"ff|latch|mem", cell["type"], re.I):
            continue
        for pin, direction in cell["port_directions"].items():
            if direction == "input":
                frontier.extend((bit, distance + 1) for bit in cell["connections"][pin])
    return distances


def downstream(module, roots):
    consumers = defaultdict(set)
    cells = module["cells"]
    for name, cell in cells.items():
        if re.search(r"ff|latch|mem", cell["type"], re.I):
            continue
        for pin, direction in cell["port_directions"].items():
            if direction == "input":
                for bit in cell["connections"][pin]:
                    if isinstance(bit, int):
                        consumers[bit].add(name)
    frontier = list(roots)
    seen = set()
    while frontier:
        for name in consumers[frontier.pop()] - seen:
            seen.add(name)
            cell = cells[name]
            for pin, direction in cell["port_directions"].items():
                if direction == "output":
                    frontier.extend(cell["connections"][pin])
    return seen


def public_bit(module, bit):
    for name, net in module["netnames"].items():
        if not net["hide_name"] and bit in net["bits"]:
            index = net["bits"].index(bit)
            if len(net["bits"]) == 1:
                return name
            if net.get("upto"):
                index = len(net["bits"]) - 1 - index
            return f'{name}[{index + net.get("offset", 0)}]'
    return None


def locate(coarse, registers, reports, signal=None):
    if signal:
        roots = net_bits(coarse, signal)
        if not roots:
            raise ValueError(f"critical signal {signal!r} not found in the baseline coarse netlist")
        return {"kind": "manual", "endpoint": signal}, cone(coarse, roots)
    for report in ("critical-path.json", "reg-path.json"):
        path = reports / report
        if not path.is_file():
            continue
        checks = json.loads(path.read_text())["checks"]
        for check in sorted(checks, key=lambda row: row["slack"]):
            end = check["endpoint"]
            capture = registers.get(end.rpartition("/")[0])
            out = end.split("[", 1)[0] in coarse["ports"]
            start = check["startpoint"]
            launch = registers.get(start.rpartition("/")[0])
            start_bits = [launch[0]] if launch else net_bits(coarse, start)
            if capture:
                roots = [capture[1]]
                kind = "register-to-register" if launch or report == "reg-path.json" else "register-capture"
            elif out and coarse["ports"][end.split("[", 1)[0]]["direction"] == "output":
                roots, kind = net_bits(coarse, end), "output"
            else:
                continue
            distances = cone(coarse, roots)
            if start_bits:
                forward = downstream(coarse, start_bits)
                distances = {name: depth for name, depth in distances.items() if name in forward}
            if distances:
                return {"kind": kind, "startpoint": start, "endpoint": end,
                        "capture_rtl": public_bit(coarse, capture[0]) if capture else end,
                        "launch_rtl": public_bit(coarse, start_bits[0]) if start_bits else None,
                        "slack_seconds": check["slack"]}, distances
    return {}, {}
