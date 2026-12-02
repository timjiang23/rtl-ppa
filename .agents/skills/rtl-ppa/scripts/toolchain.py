"""Provision a reusable native RTL and timing toolchain on Debian 13 x86-64."""
from datetime import date, datetime
import json
import lzma
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import tempfile

from flow_files import download_checked, verify_sha256


SNAPSHOT = "https://snapshot.debian.org/archive/debian/20261103T013555Z"
LOCAL_PACKAGES = Path(__file__).resolve().parents[1] / "assets" / "toolchain" / "debian13-x86_64"
OPENSTA_VERSION = "3.2.0"
MIN_YOSYS_VERSION = (0, 66)
MIN_ABC_BUILD = date(2026, 7, 9)
PACKAGES = {
    "pool/main/i/iverilog/iverilog_12.0-2+b1_amd64.deb":
        "febe027d2d3f5a7e570844d55758339ab5490acc09f404f214a8719d89d07056",
    "pool/main/y/yosys/yosys_0.66-1_amd64.deb":
        "71031750ac64270058db50f6b4c193076589c036002812fa4d4ed65bc5f1b730",
    "pool/main/y/yosys/yosys-abc_0.66-1_amd64.deb":
        "0decb4570fc23fc6462f53ff097639db5c71845f0d794783832403fe225ec4bc",
}
MARKER = "sky130-skill-toolchain.json"
WRAPPER_HEAD = """#!/bin/sh
set -eu
root="$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)"
"""


def supported_platform():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        return False
    release_file = Path("/etc/os-release")
    if not release_file.is_file():
        return False
    release = release_file.read_text(encoding="utf-8")
    values = dict(line.split("=", 1) for line in release.splitlines() if "=" in line)
    return values.get("ID", "").strip('"') == "debian" and values.get("VERSION_ID", "").strip('"') == "13"


def unpack_opensta(executable):
    assets = Path(__file__).resolve().parents[1] / "assets" / "opensta"
    metadata = json.loads((assets / "runtime.json").read_text(encoding="utf-8"))
    if metadata["version"] != OPENSTA_VERSION:
        raise ValueError(f"expected bundled OpenSTA {OPENSTA_VERSION}, found {metadata['version']}")
    archive = assets / "sta-linux-x86_64.xz"
    verify_sha256(archive, metadata["archive_sha256"])
    executable.parent.mkdir(parents=True, exist_ok=True)
    with lzma.open(archive, "rb") as source, executable.open("xb") as target:
        shutil.copyfileobj(source, target)
    verify_sha256(executable, metadata["executable_sha256"])
    executable.chmod(0o755)


def probe_version(executable, flags, timeout, log=None, env=None):
    command = [str(executable), *flags]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, text=True,
                            errors="replace", timeout=timeout)
    if log is not None:
        log.write_text(shlex.join(command) + "\n" + result.stdout, encoding="utf-8")
    result.check_returncode()
    return result.stdout.strip()


def check_opensta(executable, timeout, log=None, env=None):
    version = probe_version(executable, ("-version",), timeout, log, env)
    if version != OPENSTA_VERSION:
        raise ValueError(f"OpenSTA {OPENSTA_VERSION} is required; {executable} reported {version!r}")
    return version


def check_yosys(executable, timeout, log=None, env=None):
    version = probe_version(executable, ("-V",), timeout, log, env)
    match = re.match(r"Yosys (\d+)\.(\d+)\b", version)
    if not match or tuple(map(int, match.groups())) < MIN_YOSYS_VERSION:
        minimum = ".".join(map(str, MIN_YOSYS_VERSION))
        raise ValueError(f"Yosys {minimum} or newer is required; {executable} reported {version!r}. "
                         "Load the updated toolchain's activate.sh.")
    return version


def check_abc(executable, timeout, log=None, env=None):
    version = probe_version(executable, ("-q", "version"), timeout, log, env)
    match = re.search(r"\(compiled ([A-Z][a-z]{2}\s+\d{1,2}\s+\d{4}) \d{2}:\d{2}:\d{2}\)", version)
    if not match or datetime.strptime(match[1], "%b %d %Y").date() < MIN_ABC_BUILD:
        raise ValueError(f"ABC build {MIN_ABC_BUILD} or newer is required; "
                         f"{executable} reported {version!r}. Load the updated toolchain's activate.sh.")
    return version


def setup_wrappers(root):
    bin_dir = root / "bin"
    bin_dir.mkdir()
    (root / "tmp").mkdir()
    ivl_path = "native/usr/lib/x86_64-linux-gnu/ivl"
    for name in ("iverilog", "vvp", "yosys", "yosys-abc", "sta"):
        wrapper = bin_dir / name
        flags = f' -B "$root/{ivl_path}"' if name == "iverilog" else ""
        wrapper.write_text(WRAPPER_HEAD + 'export TMPDIR="$root/tmp"\n'
                           + f'exec "$root/native/usr/bin/{name}"{flags} "$@"\n',
                           encoding="utf-8")
        wrapper.chmod(0o755)

    (root / "activate.sh").write_text("""# Source with Bash to enable the installed EDA tools.
eda_toolchain_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$eda_toolchain_root/bin:$PATH"
unset eda_toolchain_root
""", encoding="utf-8")


def check_tools(root):
    probes = [("iverilog", "-V"), ("vvp", "-V")]
    env = os.environ.copy()
    env["PATH"] = f"{root / 'bin'}{os.pathsep}{env.get('PATH', '')}"
    for name, *args in probes:
        result = subprocess.run([str(root / "bin" / name), *args], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=env, text=True, timeout=30)
        if not result.stdout.strip() or "Unable to get version" in result.stdout:
            raise ValueError(f"incomplete version probe for {name}: {result.stdout.strip()}")
        print(result.stdout.splitlines()[0])
    print(check_yosys(root / "bin" / "yosys", 30, env=env))
    print(check_abc(root / "bin" / "yosys-abc", 30, env=env))
    print(check_opensta(root / "bin" / "sta", 30, env=env))


def install(out):
    if not supported_platform():
        raise ValueError("the pinned installer supports Debian 13 x86-64; use the target project's native tools on other platforms")

    out = out.expanduser().resolve()
    if shlex.quote(str(out)) != str(out) or ":" in str(out):
        raise ValueError("choose a toolchain path without spaces or shell special characters for Icarus Verilog")
    identity = {"snapshot": SNAPSHOT, "packages": PACKAGES, "opensta_version": OPENSTA_VERSION}
    marker = out / MARKER
    if out.exists():
        if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")) == identity:
            check_tools(out)
            print(out / "activate.sh")
            return
        raise ValueError(f"destination already exists: {out}. Choose a new toolchain root.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".eda-", dir=out.parent) as work:
        staging = Path(work) / "toolchain"
        native = staging / "native"
        native.mkdir(parents=True)
        for path, digest in PACKAGES.items():
            name = Path(path).name
            if LOCAL_PACKAGES.is_dir():
                local = LOCAL_PACKAGES / name
                if not local.is_file():
                    raise ValueError(f"missing bundled package {local}; update the complete GitHub checkout")
                verify_sha256(local, digest)
            else:
                local = Path(work) / name
                download_checked(f"{SNAPSHOT}/{path}", local, digest)
            subprocess.run(["dpkg-deb", "-x", str(local), str(native)], check=True)

        unpack_opensta(native / "usr" / "bin" / "sta")
        setup_wrappers(staging)
        check_tools(staging)
        (staging / MARKER).write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
        if out.exists():
            raise ValueError(f"destination already exists: {out}")
        staging.rename(out)
    print(out / "activate.sh")
