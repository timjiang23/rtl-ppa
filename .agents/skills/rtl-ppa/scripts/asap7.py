"""Provision bundled ASAP7 TT standard-cell libraries."""
import hashlib
import json
from pathlib import Path
import re
import tempfile

from flow_files import check_files, copy_notices, extract_bundle, verify_sha256


ASSETS = Path(__file__).resolve().parents[1] / "assets/asap7"
TRACKS = ("6", "7.5")
DEFAULT_TRACK = TRACKS[0]
VTS = ("RVT", "LVT", "SLVT")
VT_TAGS = dict(zip(VTS, ("R", "L", "SL")))
FAMILIES = ("AO", "INVBUF", "OA", "SEQ", "SIMPLE")
MARKER = "asap7-skill-pdk.json"


# v26 TT SIMPLE sources close the library before the last cell.
SIMPLE_TT_DIGESTS = {
    "RVT": "26e0d5a7c502a8551ac97dcc857b906d1732172b9ed03bf79349425272a2f601",
    "LVT": "5fa0b2ebd1cb1f05bd7cd76be9e8fcba8d30ab506189e8a74960a0674568e6f4",
    "SLVT": "19ad18731466ee90d89bc85bd7c4a0329e9956db6190f311ea1156b058019f6b",
}

# These 6T SIMPLE variants lack the per-input output timing arcs that ABC sizing requires.
ABC_SIZING_EXCLUSIONS = ("NOR3xp33_ASAP7_6t_*", "NOR4x3f_ASAP7_6t_*",
                         "NOR4xp25_ASAP7_6t_*", "NOR5xp2_ASAP7_6t_*")


def prepare_liberty(libraries, out):
    originals = {f"asap7sc6t_SIMPLE_{vt}_TT_nldm_211010.lib": digest
                 for vt, digest in SIMPLE_TT_DIGESTS.items()}
    prepared = []
    notes = []
    audit = []
    for library in libraries:
        data = library.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        entry = {"source": str(library), "source_sha256": digest}
        expected = originals.get(library.name)
        if expected is not None and digest == expected:
            # Zero area in the bundled low-Vt tables would bias ABC's cost.
            vt = library.name.split("_")[2]
            if vt in ("LVT", "SLVT"):
                entry["mapping_exclusions"] = [f"{cell}_ASAP7_6t_{VT_TAGS[vt]}"
                                               for cell in ("NOR3x1f", "XOR2xp5r")]
            old = b"\n}\n\n  cell (NAND5xp2R_ASAP7_6t_"
            corrected = b"\n\n  cell (NAND5xp2R_ASAP7_6t_"
            if data.count(old) != 1:
                raise ValueError(f"unexpected ASAP7 Liberty structure: {library}")
            target = out / "compatible-libs" / library.name
            target.parent.mkdir(exist_ok=True)
            data = data.replace(old, corrected, 1)
            target.write_bytes(data)
            notes.append(f"{library} -> {target} (removed early library closing brace)")
            library = target
        header = data.splitlines()[:200]
        metadata = {}
        for line in header:
            unit = re.search(rb'\b(time_unit|voltage_unit)\s*:\s*"([^"]+)"', line)
            capacitance = re.search(rb'\bcapacitive_load_unit\s*\(([^)]+)\)', line)
            nominal = re.search(rb'\b(nom_(?:process|voltage|temperature))\s*:\s*([-+\d.eE]+)', line)
            if nominal:
                metadata[nominal[1].decode()] = float(nominal[2])
            if unit:
                metadata[unit[1].decode()] = unit[2].decode()
            if capacitance:
                metadata["capacitance_unit"] = re.sub(rb'\s+', b'', capacitance[1]).decode()
        entry.update(effective_file=str(library), effective_sha256=hashlib.sha256(data).hexdigest(),
                     **metadata)
        audit.append(entry)
        prepared.append(library)
    if notes:
        (out / "liberty-compat.log").write_text("\n".join(notes) + "\n", encoding="utf-8")
    units = ("time_unit", "capacitance_unit", "voltage_unit")
    corner = ("nom_process", "nom_voltage", "nom_temperature")
    def conflicts(keys):
        return [key for key in keys if len({entry.get(key) for entry in audit}) > 1]
    missing = {entry["source"]: [unit for unit in units if unit not in entry] for entry in audit
               if any(unit not in entry for unit in units)}
    (out / "liberty-audit.json").write_text(json.dumps(
        {"libraries": audit, "unit_conflicts": conflicts(units), "corner_conflicts": conflicts(corner),
         "missing_units": missing}, indent=2) + "\n", encoding="utf-8")
    return prepared


def adder_map(libraries, primary_vt, out):
    matches = [lib for lib in libraries
               if lib.name.startswith(("asap7sc6t_SIMPLE_", "asap7sc7p5t_SIMPLE_"))
               and f"_SIMPLE_{primary_vt}_TT_" in lib.name]
    if len(matches) != 1:
        raise ValueError(f"FA/HA mapping needs one ASAP7 {primary_vt} TT SIMPLE Liberty")
    six_track = matches[0].name.startswith("asap7sc6t_")
    suffix = f"ASAP7_{'6t' if six_track else '75t'}_{VT_TAGS[primary_vt]}"
    fa = f"{'FAxp33' if six_track else 'FAx1'}_{suffix}"
    ha = f"HAxp5_{suffix}"
    library = matches[0].read_text(encoding="utf-8")
    for cell in (fa, ha):
        if f"cell ({cell})" not in library:
            raise ValueError(f"missing adder cell {cell} in {matches[0]}")
    template = ASSETS.parent / "asap7-adders.v"
    defines = f"`define RTL_PPA_FA {fa}\n`define RTL_PPA_HA {ha}\n"
    target = out / "asap7-adders.v"
    target.write_text(defines + template.read_text(encoding="utf-8"), encoding="utf-8")
    return target


def track_library(track):
    if track == "6":
        return Path("asap7/libs.ref/asap7sc6t_26"), "asap7sc6t", (*FAMILIES, "CKINVDC")
    return Path("asap7/libs.ref/asap7sc7p5t_28"), "asap7sc7p5t", FAMILIES


def tt_libs(root, vts, track=DEFAULT_TRACK):
    cell_root, prefix, families = track_library(track)
    lib_dir = root / cell_root / "lib"
    if not lib_dir.is_dir():
        lib_dir = root.joinpath(*cell_root.parts[1:], "lib")
    libraries = []
    for vt in vts:
        for family in families:
            pattern = f"{prefix}_{family}_{vt}_TT_nldm_*.lib"
            matches = sorted(path for path in lib_dir.glob(pattern)
                             if "_FAKE" not in path.name and path.is_file())
            if len(matches) != 1:
                raise ValueError(f"expected one ASAP7 {track}-track {vt} TT {family} Liberty under {lib_dir}, "
                                 f"found {len(matches)}. Check the installed --track and --vt.")
            libraries.extend(matches)
    return libraries


def install_asap7(out, vts, track=DEFAULT_TRACK):
    out = out.expanduser().resolve()
    cell_root, _, _ = track_library(track)
    assets = ASSETS.with_name("asap7-6t") if track == "6" else ASSETS
    metadata = json.loads((assets / "provenance.json").read_text(encoding="utf-8"))
    if track == "6":
        identity = {"revision": metadata["revision"], "track": track, "profile": "rtl"}
        available_bundles = metadata["tt_bundles"]
    else:
        identity = {"orfs": metadata["orfs"], "profile": "rtl"}
        available_bundles = {
            "RVT": {"archive": "asap7-rvt-tt.tar.xz", "sha256": metadata["bundle_sha256"],
                    "files": metadata["bundle_files"]},
            **metadata["tt_bundles"],
        }
    if vts != ["RVT"]:
        identity["vt"] = sorted(vts)

    bundles = [available_bundles[vt] for vt in vts]
    required = {cell_root / name for bundle in bundles for name in bundle["files"]}
    marker = out / MARKER
    if out.exists():
        if marker.is_file():
            installed = json.loads(marker.read_text(encoding="utf-8"))
            if installed in (identity, {**identity, "profile": "rvt"}):
                check_files(out, required)
                print(out)
                return
        raise ValueError(f"destination already exists: {out}. Choose a new PDK root.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".asap7-", dir=out.parent) as temp:
        staging = Path(temp) / "pdk"
        staging.mkdir()
        for bundle in bundles:
            archive = assets / bundle["archive"]
            verify_sha256(archive, bundle["sha256"])
            extract_bundle(archive, staging, {cell_root / name for name in bundle["files"]})
        notice_dir = staging / "asap7/licenses"
        notice_dir.parent.mkdir(parents=True, exist_ok=True)
        copy_notices(assets, notice_dir)
        check_files(staging, required)
        (staging / MARKER).write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
        if out.exists():
            raise ValueError(f"destination already exists: {out}")
        staging.rename(out)
    print(out)
