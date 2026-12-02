"""Describe collected memories before Yosys lowers them to logic."""
import json


def report(snapshot, out, large_bits):
    modules = json.loads(snapshot.read_text())["modules"]
    objects = []
    for module, data in modules.items():
        for name, cell in data.get("cells", {}).items():
            if cell["type"] != "$mem_v2":
                continue
            p = cell["parameters"]
            number = lambda key: int(p[key], 2)
            depth, width = number("SIZE"), number("WIDTH")
            en = cell["connections"]["WR_EN"]
            objects.append({
                "name": f"{module}/{name}", "source": cell["attributes"].get("src"),
                "depth": depth, "width": width, "bits": depth * width,
                "large": depth * width >= large_bits,
                "read_ports": number("RD_PORTS"), "write_ports": number("WR_PORTS"),
                "read_latency_cycles": [int(bit) for bit in reversed(p["RD_CLK_ENABLE"])][:number("RD_PORTS")],
                "read_clock_polarity": p["RD_CLK_POLARITY"],
                "write_clock_polarity": p["WR_CLK_POLARITY"],
                "read_transparency_mask": p["RD_TRANSPARENCY_MASK"],
                "read_collision_x_mask": p["RD_COLLISION_X_MASK"],
                "write_enable_groups_per_port": [
                    len(set(en[i:i + width])) for i in range(0, len(en), width)],
                "read_clocks": cell["connections"]["RD_CLK"],
                "write_clocks": cell["connections"]["WR_CLK"],
                "read_reset": {key: cell["connections"][key] for key in ("RD_ARST", "RD_SRST")},
                "read_reset_values": {key: p[key] for key in ("RD_ARST_VALUE", "RD_SRST_VALUE")},
                "initialized_bits": sum(bit in "01" for bit in p["INIT"]),
            })
    summary = {"memory_count": len(objects), "total_bits": sum(o["bits"] for o in objects),
               "large_warning_threshold_bits": large_bits, "memory_logic_area": None, "objects": objects}
    (out / "memory.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = [f"{len(objects)} memories, {summary['total_bits']} bits; memory logic area N/A"]
    for obj in objects:
        lines.append(f"{'WARNING: large memory: ' if obj['large'] else ''}{obj['name']} "
                     f"{obj['depth']} x {obj['width']}")
    (out / "memory.rpt").write_text("\n".join(lines) + "\n")
    return summary
