# rtl-ppa

在 Codex 中用 `$rtl-ppa` 做 RTL 仿真、形式验证、ASIC 综合、静态时序和功耗分析。

在 Codex 中打开本公开仓库，或把完整的 `.agents/skills/rtl-ppa/` 目录放进目标 RTL 仓库的 `.agents/skills/`。保留脚本、参考资料和资源。已有独立检出时，用 `git pull --ff-only` 更新。

Debian 13 x86-64 的完整检出包含 Icarus、Yosys/ABC、OpenSTA 和离线 PDK。安装时从检出目录读取并校验本地安装包。

```bash
flow="$PWD/.agents/skills/rtl-ppa/scripts/flow.py"
python3 "$flow" toolchain --out "$PWD/build/rtl-ppa-tools"
source "$PWD/build/rtl-ppa-tools/activate.sh"
```

[技能说明和运行命令](.agents/skills/rtl-ppa/SKILL.md)

## 综合探索

日常迭代使用一次默认综合与 OpenSTA。需要达到明确的面积或时序目标时，用 focused 模式。每个 track 先跑基线，未达目标时最多加跑一次 ABC：

```bash
skill=.agents/skills/rtl-ppa
bench="$skill/assets/p0-bench"
python3 "$skill/scripts/sweep.py" --profile focused --track 6 \
  --top prefix_odd --min-setup-slack 980 --area-budget 6.7 \
  --sdc "$bench/virtual.sdc" \
  --out build/prefix-sweep "$bench/datapath.v"
```

[算术架构、等价验证和候选筛选](.agents/skills/rtl-ppa/references/exploration.md)

综合策略候选共享同一份 RTL。优化前后 RTL 的等价验证用独立的 `equivalence.py` 或 RTL harness。

[ORFS 对照与双 track 控制变量实验](ORFS-BENCHMARK.md)
