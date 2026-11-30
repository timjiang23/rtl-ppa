# OpenSTA 3.2.0 corresponding source

OpenSTA commit `9d378b5c1b5e3eeb3b23623a00640685eb903819` comes from [OpenSTA](https://github.com/The-OpenROAD-Project/OpenSTA). The archive retains the production source and build inputs. Large regression fixtures, examples and documentation are available upstream. OpenSTA is licensed under GPL-3.0. The complete OpenSTA license is in `opensta/LICENSE`.

CUDD 3.0.0 is the unmodified upstream source archive from [CUDD](https://github.com/ivmai/cudd/tree/cudd-3.0.0). Its license is inside that archive. The exact Eigen headers and CMake data come from Debian's `libeigen3-dev 3.4.0-5`, with its copyright file included.

On Debian 13 x86-64, install the build tools and system headers via `apt install build-essential cmake flex bison m4 swig tcl8.6-dev zlib1g-dev`. Use `./build-opensta.sh /path/to/writable-build`. Set `TMPDIR` to a writable directory if the system temporary directory is unavailable. The build uses system Tcl and zlib.
