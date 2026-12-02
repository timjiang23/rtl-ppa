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

## RTL-first 综合

日常运行 Normal，只用 ASAP7 6T RVT TT 的基线。仅在存在可量化的面积或时序瓶颈时使用 Focused 或 Explore。两者分别最多运行 4 个和 8 个候选，包含基线；每次固定一个 track。

```bash
skill=.agents/skills/rtl-ppa
bench="$skill/assets/p0-bench"
python3 "$skill/scripts/sweep.py" --profile focused \
  --top prefix_odd --min-setup-slack 980 --area-budget 6.7 --delay-ps 800 \
  --sdc "$bench/virtual.sdc" --out build/prefix-sweep "$bench/datapath.v"
python3 "$skill/scripts/rtl_compare.py" --profile explore --delay-ps 800 --top prefix_odd \
  --original "$bench/datapath.v" --revised "$bench/revised.v" \
  --sdc "$bench/virtual.sdc" --out build/rtl-comparison
```

每版 RTL 用同一评估环境和搜索预算独立探索，保留固定基线差值，同时比较 Pareto、最佳面积、最佳时序和有活动证据的最低功耗。等价验证按需针对修改后的 RTL 独立运行。

[运行细节](.agents/skills/rtl-ppa/references/exploration.md) · [ORFS 对照](ORFS-BENCHMARK.md) · [RTL-first 实测](RTL-FIRST-BENCHMARK.md)

[GPU RTL 前沿基准](FRONTIER-BENCHMARK.md)
