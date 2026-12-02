"""File helpers for the bundled PDK and toolchain."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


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


def check_files(root, required):
    for relative in sorted(required):
        path = root / relative
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"missing PDK file: {path}")
