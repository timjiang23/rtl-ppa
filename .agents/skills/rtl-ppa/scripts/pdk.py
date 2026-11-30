"""Install the skill's pinned SKY130A data into a caller-chosen directory."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "sky130"
METADATA = "sky130-skill-pdk.json"
HD = Path("sky130A/libs.ref/sky130_fd_sc_hd")
CORNERS = ("tt_025C_1v80", "ss_100C_1v60", "ff_n40C_1v95")
RTL_FILES = {
    HD / "lib" / f"sky130_fd_sc_hd__{corner}.lib" for corner in CORNERS
} | {HD / "verilog/primitives.v", HD / "verilog/sky130_fd_sc_hd.v"}
OPEN_PDKS_FILES = RTL_FILES | {
    HD / "lef/sky130_fd_sc_hd.lef",
    HD / "gds/sky130_fd_sc_hd.gds",
    Path("sky130A/.config/nodeinfo.json"),
}


def verify_sha256(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def download_checked(url, local, digest):
    print(f"Downloading {local.name}", file=sys.stderr)
    subprocess.run(["curl", "-fLsS", "--retry", "2", "--connect-timeout", "20",
                    "--max-time", "600", "-o", str(local), url], check=True)
    verify_sha256(local, digest)


def extract_bundle(bundle, dest, required):
    extracted = set()
    with tarfile.open(bundle, "r:xz") as archive:
        for entry in archive:
            relative = Path(entry.name)
            if relative not in required or relative in extracted or not entry.isfile():
                raise ValueError(f"unexpected file in bundled PDK archive: {entry.name}")
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(entry) as source, target.open("xb") as stream:
                shutil.copyfileobj(source, stream)
            extracted.add(relative)
    if extracted != required:
        raise ValueError("bundled PDK archive is incomplete")


def copy_notices(assets, dest):
    license_dir = dest
    license_dir.mkdir()
    for path in sorted(assets.glob("LICENSE*")) + [assets / "provenance.json"]:
        shutil.copyfile(path, license_dir / path.name)


def fetch_open_pdks(metadata, dest, downloads):
    release = metadata["release"]
    for archive, digest in metadata["archives"].items():
        local = downloads / archive
        download_checked(f"{release}/{archive}", local, digest)

    for archive in metadata["archives"]:
        subprocess.run(["tar", "--zstd", "-xf", str(downloads / archive), "-C", str(dest),
                        "--no-same-owner", "--no-same-permissions"], check=True)


def check_files(root, required):
    for relative in sorted(required):
        path = root / relative
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"missing PDK file: {path}")


def install(profile, out):
    out = out.expanduser().resolve()
    metadata = json.loads((ASSETS / "provenance.json").read_text(encoding="utf-8"))
    identity = {"open_pdks": metadata["open_pdks"], "profile": profile}
    required = RTL_FILES if profile == "rtl" else OPEN_PDKS_FILES
    marker = out / METADATA

    if out.exists():
        if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")) == identity:
            check_files(out, required)
            print(out)
            return
        raise ValueError(f"destination already exists: {out}. Choose a new PDK root.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sky130-", dir=out.parent) as temp:
        staging = Path(temp) / "pdk"
        staging.mkdir()
        if profile == "rtl":
            bundle = ASSETS / "sky130a-hd.tar.xz"
            verify_sha256(bundle, metadata["rtl_bundle_sha256"])
            extract_bundle(bundle, staging, RTL_FILES)
            copy_notices(ASSETS, staging / "sky130A/licenses")
        else:
            fetch_open_pdks(metadata, staging, Path(temp))

        check_files(staging, required)
        (staging / METADATA).write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
        if out.exists():
            raise ValueError(f"destination already exists: {out}")
        staging.rename(out)
    print(out)
