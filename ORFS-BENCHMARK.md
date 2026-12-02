# ORFS 综合对照与回归

开发基线为 GitHub main 的 `fb818c4c4b739bb0e8be876054cdcf3a1ccba247`。上游参考为 ORFS `58710a4b342a6f8b3e4b1a87b51def0e2121bcc6` 的 Yosys 综合、operator wrapper、ABC 与 ASAP7 原生加法映射脚本。运行环境使用内置 Yosys 0.66、配套 ABC、OpenSTA 3.2.0 和 Icarus 12.0。没有引入 ORFS 运行依赖。

## FA/HA 控制变量

组合 datapath 使用相同 RTL、Sklansky、ABC Default、RVT TT 和 1500 ps 虚拟时钟 SDC。无门控，无布线寄生。下表面积为各库报告值，setup 为 OpenSTA 最差 setup slack（ps）。与旧流程对照时保留其原有强制 `arith_tree`，新流程的其他四组为独立开关的全因子对比。

| 模式 | 6T 面积 | 6T setup | 7.5T 面积 | 7.5T setup | 每 track FA / HA | 数据输入接常数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 通用门 | 130.893 | +60.56 | 161.561 | +87.19 | 0 / 0 | 0 |
| 仅 arith_tree | 130.893 | +60.56 | 161.561 | +87.19 | 0 / 0 | 0 |
| 仅后提取原生映射 | 122.355 | −104.52 | 153.513 | −77.23 | 217 / 242 | 0 |
| arith_tree + 后提取 | 122.355 | −104.52 | 153.513 | −77.23 | 217 / 242 | 0 |
| 旧版提前映射 | 187.837 | −112.55 | 235.263 | −156.43 | 455 / 233 | 150 |

常数连接来自 `mapped.json` 的 A、B、CI 数据引脚，实例按是否存在常数计数。这个样例中，单独开关 `arith_tree` 不改变结果。映射阶段的变更消除了 150 个常数数据输入实例，并让原生映射面积相对旧版下降约 35%。对比通用门，原生映射面积约低 5–7%，但出现 setup 违例，因此保持 opt-in。控制实验支持映射阶段与过早固化位片有关的判断，未把剩余时序差距归因到单一单元。新四组全部通过双 track 门级功能仿真，setup/hold 报告齐全。

## ABC 与回归

以下是历史 Quick Sweep 数据。当前使用 Normal、Focused 和 Explore，见 [RTL-first 基准](RTL-FIRST-BENCHMARK.md)。

17 位减法器的 RVT TT Quick Sweep 使用相同的 1500 ps SDC。下面每格为「面积 / setup slack ps」。

| Track | Default | Area | Speed |
| --- | --- | --- | --- |
| 6T | 6.520 / 951.40 | 6.660 / 1019.03 | 6.987 / 1029.31 |
| 7.5T | 8.150 / 1001.52 | 8.369 / 1086.09 | 8.646 / 1093.51 |

ORFS 的 `map -B 0.9` 在固定 6T 工具链复现 `Delay > 0` 断言，Area 保留 `&nf -a`。Speed 使用一轮参考 ORFS 的结构选择和 ABC 目标映射，双 track 的 3 fF driver/load 专项通过。六条 Quick 候选均有完整映射、有效约束和匹配的 Liberty 审查，排名没有运行等价流程。

- 综合开发回归包括原生 FA/HA 常数连接检查、双 track 门级 RTL datapath 对比、Booth 有符号与截断无符号各 4096 对操作数穷举、DFF 复位／使能、ICG 功能与 STA、存储映射前保护及 VCD／SAIF 功耗回归。
- RTL 等价专项分别通过组合 `PROVEN`、同步复位时序 `BOUNDED_PASS`（8 步）、延迟对齐 RTL harness 的 8 步 BMC。
- 使用 `bash .agents/skills/rtl-ppa/scripts/tests/benchmark.sh NEW_DIR` 跑综合开发回归。用同目录下 `rtl_equivalence.sh NEW_DIR` 跑独立 RTL 检查。用 `asap7_compare.py --top datapath --adder-arch sklansky` 分别加无附加选项、`--arith-tree`、`--asap7-adders` 和两者复跑矩阵；RTL 与 SDC 在 `assets/p0-bench/`。
