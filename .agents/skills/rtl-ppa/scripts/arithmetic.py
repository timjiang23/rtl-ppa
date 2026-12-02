"""Inventory arithmetic operators and validate requests for the native Booth pass."""
import json

ADDERS = ("default", "brent-kung", "han-carlson", "kogge-stone", "sklansky")
MULTIPLIERS = ("default", "base", "booth", "booth-lowpower")
ARITHMETIC = {"$add", "$sub", "$mul", "$alu", "$lcu", "$macc", "$macc_v2"}


def inventory(path, top):
    cells = json.loads(path.read_text())["modules"][top]["cells"]
    return cells, [
        {"name": name, "type": cell["type"], "source": cell["attributes"].get("src"),
         "parameters": {key: int(value, 2) if set(value) <= {"0", "1"} else value
                        for key, value in cell["parameters"].items()}}
        for name, cell in cells.items() if cell["type"] in ARITHMETIC
    ]


def check_booth(cells, operators, mode):
    multipliers = [op for op in operators if op["type"] == "$mul"]
    if not multipliers:
        raise ValueError(f"{mode}: no inferred multiplier")
    for op in multipliers:
        p = op["parameters"]
        if min(p["A_WIDTH"], p["B_WIDTH"]) < 4 or p["Y_WIDTH"] < 8:
            raise ValueError(f"{mode}: {op['name']} falls below Yosys Booth's 4x4/8-bit minimum")
        if mode == "booth-lowpower" and not (p["A_SIGNED"] and p["B_SIGNED"]):
            raise ValueError(f"{mode}: {op['name']} requires two signed operands")
        bits = set(cells[op["name"]]["connections"]["Y"])
        for other in operators:
            if other is op:
                continue
            cell = cells[other["name"]]
            if any(bits.intersection(cell["connections"][pin])
                   for pin, direction in cell["port_directions"].items() if direction == "input"):
                raise ValueError(f"{mode}: {op['name']} feeds {other['type']}; use base/default to preserve MACC fusion")
