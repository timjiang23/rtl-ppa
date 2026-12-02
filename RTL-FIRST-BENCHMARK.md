# RTL-first 综合基准

开发分支基于 GitHub main `fb818c4c4b739bb0e8be876054cdcf3a1ccba247`。离线工具为 Yosys 0.66（`86f2ddeb`）、配套 ABC 1.01、OpenSTA 3.2.0 和 Icarus 12.0。内置库覆盖 ASAP7 6T v26 和 7.5T v28 的 TT 角。下文未标注 track 的实验统一使用 6T RVT TT。

## ORFS 源码对照

复核了 ORFS `58710a4b342a6f8b3e4b1a87b51def0e2121bcc6` 的 `synth.tcl`、`synth_preamble.tcl`、算术 operator wrapper、ASAP7 adder map 和 ABC 脚本。源码链接见[参考说明](.agents/skills/rtl-ppa/references/exploration.md#orfs-逻辑综合参考)。

| 项目 | 本流程采用的实现 |
| --- | --- |
| Yosys | 粗粒度综合保留 alumacc 融合和运算器快照，随后进行通用技术映射 |
| Prefix 与 Booth | 加载已安装 Yosys choices，使用 Yosys 原生 Booth；先检查宽度和 MACC 融合风险 |
| FA/HA | 优化后的通用网表先 `extract_fa`，再绑定 ASAP7 单元；`arith_tree` 独立控制 |
| ICG 和 DFF | 在专用单元映射后、ABC 前运行 `clockgate` 和 `dfflibmap`。默认共享使能组 ≥4 |
| ABC | Speed 使用一轮 ORFS 风格结构选择；Area 保留经实测的 `&nf -a`，固定 6T 工具链触发 ORFS Area 脚本的 `Delay > 0` 断言 |
| 网表与 PPA | `check -assert -mapped`、Liberty 哈希／单位和 coverage 检查，OpenSTA 检查约束和 setup／hold，默认不追加 buffer／upsize／dnsize |

未复制上游源码。算术包装、ABC9 operator swapping 和物理阶段不在本流程内。默认保留 RTL 的未定义值语义，未移植 ORFS 的全局 `setundef -zero`。

## 原生 FA/HA 控制实验

对同一 datapath 固定 RTL、Sklansky、ABC Default、TT/RVT 和 1500 ps SDC。原旧流程保留其强制算术树行为。新流程的独立开关矩阵见 [ORFS 控制实验](ORFS-BENCHMARK.md#faha-控制变量)。下表以映射网表连接复核，Direct INV 指 A 直接接到原生 FA/HA 的 CON 或 SN 的反相器。

| Track | 提取方式 | FA/HA 合计 | 数据输入接常数的实例 | Direct INV | 面积 | Setup slack (ps) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 6T | 旧提前映射 | 688 | 150 | 1004 | 187.837 | −112.55 |
| 6T | 后提取 | 459 | 0 | 704 | 122.355 | −104.52 |
| 7.5T | 旧提前映射 | 688 | 150 | 984 | 235.263 | −156.43 |
| 7.5T | 后提取 | 459 | 0 | 682 | 153.513 | −77.23 |

后提取消除了常数输入实例，并减少了约 30% 的直接反相器。CON／SN 的负极性仍需在适用路径恢复。该宽 datapath 的同设置通用门版本在两种 track 都满足 setup，原生方案仍保留为按需试验。对实验数据不推断单个单元或反相器对总 slack 的独立贡献。

## 候选及 RTL 对比

候选使用同一 RTL、库和 SDC。面积用库报告单位，setup 与 hold 用 ps。完整映射及 Liberty／约束检查通过。

| 实验 | 候选数（含基线） | 代表结果 |
| --- | ---: | --- |
| Normal，17 位减法 | 1 | 面积 6.520，setup +951.40，hold +65.90 |
| Focused，17 位减法，setup 目标 +980 ps | 4 | Area 为达标最小面积，6.660 / +1019.03 / +65.90；Speed 为 6.987 / +1029.31 / +65.90 |
| Explore，组合 datapath | 6 | 关键输出 add64，尝试 ABC 和三种 Prefix。基线 129.680 / +53.20 / +53.27，Han–Carlson 132.258 / +447.14 / +53.27 |
| Explore，独立无符号乘法 | 5 | Booth 为 9.704 / +882.61 / +77.48；基线 8.585 / +928.18 / +63.33；后提取 FA/HA 为 8.223 / +939.34 / +61.49 |
| Explore，指定 MAC 网线、ABC 负载 3 fF | 4 | 算术树与基线网表相同，复用 STA；后提取 FA/HA 从 134.778 / +549.39 / +53.27 变为 124.816 / +577.65 / +61.49 |
| ICG 开／关，mapping demo | 各 1 | 默认推断 1 个 ICG，关闭后为 0；面积 10.345／10.870，setup 均 +380.31；对应 hold +26.90／+26.99 |
| RTL 前／后，固定 Normal | 各 1 | 面积 6.520 → 6.753，setup +951.40 → +972.40，hold 均 +65.90。独立组合 RTL miter 结果为 PROVEN |

表中的候选未提供逐网表工作负载活动，因此没有候选功耗排名。独立 VCD／SAIF 与 SPEF 冒烟通过，功耗报告分别为 12.8 µW 和 12.5 µW。常规自动算术推荐从 setup 的输出端口回溯到时序边界。内部端点可显式指定粗粒度网线；候选上限是预算，实际数量取决于设计结构及目标。

## 多 Vt 面积检查

同一 17 位减法器在 6T LVT、SLVT、三种 Vt 混合（Primary LVT）及 7.5T 三种 Vt 混合下完成综合与 STA。6T 原始低 Vt 库中四个单元的面积字段为零，初次混合映射用了其中 38 个实例，导致面积报告不完整。对已校验哈希的 v26 TT 库加入映射排除后，各测试均为 100% 映射覆盖、完整正面积和有效约束。

| Track／Vt | 面积 | Setup slack (ps) | Hold slack (ps) |
| --- | ---: | ---: | ---: |
| 6T LVT | 6.544 | +1045.00 | +59.58 |
| 6T SLVT | 6.544 | +1062.87 | +65.90 |
| 6T RVT/LVT/SLVT | 6.520 | +1036.90 | +58.52 |
| 7.5T RVT/LVT/SLVT | 8.150 | +1081.36 | +51.46 |

## 回归复跑

在仓库根目录加载内置工具环境后运行，三个输出目录采用新目录。

```bash
tests=.agents/skills/rtl-ppa/scripts/tests
bash "$tests/benchmark.sh" build/benchmark
bash "$tests/rtl_first.sh" build/rtl-first
bash "$tests/rtl_equivalence.sh" build/rtl-equivalence
```

- `benchmark.sh` 双 track 覆盖 RTL／门级 datapath 仿真，signed Booth-lowpower 和 unsigned Booth 的 4096 对输入，DFF reset／enable，ICG、映射检查、OpenSTA setup／hold、memory guard 和功耗冒烟。
- `rtl_first.sh` 检查限额、Focused 达标即停、临界路径触发 Prefix／Booth／FA/HA、有效性与固定策略 RTL 对比。
- `rtl_equivalence.sh` 覆盖组合 PROVEN、时序 8 步 BOUNDED_PASS，以及延迟对齐 harness 的 8 步 BMC。候选综合与排名独立运行。
