# rtl-ppa

在 Codex 中用 `$rtl-ppa` 做 RTL 仿真、形式验证、ASIC 综合、静态时序和功耗分析。

在 Codex 中打开本私有仓库，或把完整的 `.agents/skills/rtl-ppa/` 目录放进目标 RTL 仓库的 `.agents/skills/`。保留脚本、参考资料和资源。已有独立检出时，用 `git pull --ff-only` 更新。

Debian 13 x86-64 的完整检出包含 Icarus、Yosys/ABC、OpenSTA 和离线 PDK。安装时从检出目录读取并校验本地安装包。

```bash
flow="$PWD/.agents/skills/rtl-ppa/scripts/flow.py"
python3 "$flow" toolchain --out "$PWD/build/rtl-ppa-tools"
source "$PWD/build/rtl-ppa-tools/activate.sh"
```

[技能说明和运行命令](.agents/skills/rtl-ppa/SKILL.md)
