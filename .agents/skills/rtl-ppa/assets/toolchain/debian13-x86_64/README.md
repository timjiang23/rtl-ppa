# Debian 13 x86-64 toolchain packages

The package installer checks each original Debian package against the SHA-256 in `scripts/toolchain.py` before extracting it. It uses the host's system libraries.

The original package metadata and licenses are inside each Debian package. The pinned Debian snapshot also provides the corresponding source packages.

- [Icarus Verilog binary and source packages](https://snapshot.debian.org/archive/debian/20261103T013555Z/pool/main/i/iverilog/)
- [Yosys and Yosys ABC binary and source packages](https://snapshot.debian.org/archive/debian/20261103T013555Z/pool/main/y/yosys/)
