"""Select a bounded set of synthesis experiments from the baseline's timing cone."""
import json

from arithmetic import inventory
from critical import locate, module

LIMITS = {"normal": 1, "focused": 4, "explore": 8}
RULESET = "rtl-frontier-v1"


def choose(synth, sta, top, profile, objective, delay, constrained, signal=None):
    snapshot = synth / "coarse.json"
    _, operators = inventory(snapshot, top)
    registers = json.loads((synth / "register-map.json").read_text())
    path, distances = locate(module(snapshot, top), registers, sta, signal)
    related = sorted((op for op in operators if op["name"] in distances),
                     key=lambda op: (distances[op["name"]], op["name"]))
    candidates = []

    def add(name, options, reason):
        candidates.append((name, options, reason))

    if objective == "timing" and delay:
        add("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)], "timing target")
    if not constrained:
        add("area", ["--abc-strategy", "area"], "alternate ABC area mapping")
    if objective != "timing" and delay:
        add("speed", ["--abc-strategy", "speed", "--abc-delay-ps", str(delay)], "timing trade-off")

    carry = next((op for op in related if op["type"] == "$alu"
                  and op["parameters"].get("Y_WIDTH", 0) >= 8), None)
    if carry and profile == "focused":
        add("han-carlson", ["--adder-arch", "han-carlson"], "wide carry in the critical cone")
    elif carry:
        for arch in ("han-carlson", "kogge-stone", "sklansky"):
            add(f"local-{arch}", ["--local-adder", carry["name"], arch],
                f'{path["endpoint"]}: {carry["name"]}')

    def simple_product(op):
        p = op["parameters"]
        return (p["NPRODUCTS"] == 1 and p["NADDENDS"] == 0 and p["PRODUCT_NEGATED"] == 0
                and min(p["A_WIDTHS"], p["B_WIDTHS"]) >= 4 and p["Y_WIDTH"] >= 8)

    macc = [op for op in operators if op["type"] == "$macc_v2"]
    critical_macc = [op for op in related if op["type"] == "$macc_v2"]
    if any(op["parameters"]["NPRODUCTS"] == 0 and op["parameters"]["NADDENDS"] >= 3
           for op in critical_macc):
        add("arith-tree", ["--arith-tree"], "critical sum of at least three operands without products")
    product = next((op for op in critical_macc if simple_product(op)), None)
    if product and profile == "explore":
        add("local-booth", ["--local-booth", product["name"]], f'{path["endpoint"]}: {product["name"]}')
    elif product and all(simple_product(op) for op in macc):
        add("booth", ["--mul-arch", "booth"], "independent eligible multipliers")
    if profile == "explore" and any(op["parameters"]["NPRODUCTS"] > 0 for op in critical_macc):
        add("native-fa-ha", ["--asap7-adders"], "late FA/HA mapping in the critical arithmetic design")
    return path, candidates[:LIMITS[profile] - 1]
