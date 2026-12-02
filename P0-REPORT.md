# rtl-ppa P0 验收记录

旧 P0 实验保留在下方供追溯。当前策略和验收见 [ORFS 综合更新](ORFS-BENCHMARK.md)。综合候选排名现已独立于形式验证。

基线：GitHub main `b0c54e7bb7b638c346c9613ca9770883acbea26d`。工作分支：`p0-synthesis`。环境：Debian 13 x86-64，Icarus 12.0，Yosys 0.66，配套 ABC（2026-07-09 构建），OpenSTA 3.2.0。

## 交付状态

| 项 | 实现 | 边界 |
| --- | --- | --- |
| P0-01 | 全局 prefix 选择，原生 base MACC，两种 Booth，粗粒度运算器清单，实际映射日志检查 | 局部按实例切换、独立算术模块包装未实现。提前转换会拆融合的 Booth 请求被拒绝。 |
| P0-02 | 有界预设 sweep，多个目标延迟，两种 track，指定 Vt 库组，真实 STA，CSV／JSON／Markdown 和按 track 的 Pareto | 每次实验固定所选 Vt 库组。工作负载活动由调用者为每个网表准备。已验证单个有标注候选的功耗路径，多候选功耗排名 NOT_RUN。 |
| P0-03 | 组合 SAT miter、直接正边沿同步复位的有界检查，SAT 反例，sweep 状态过滤 | 门控时钟、异步复位、多时钟及黑盒的证明不在当前时钟模型内。ICG 使用独立门级回归。 |
| P0-04 | memory_map 前的容量、端口、时钟、初始化、碰撞、写使能清单。可提前中止大容量 memory | memory 实际面积 N/A。时序／组合面积分项来自按单元类型分类的 Yosys 报告，是舍入后的估算。 |
| P0-05 | Liberty 兼容和 ABC 排除流程、用户 Dont Use、跨 track 驱动／负载与单位检查、输入哈希及耗时 | 源库零面积或未知单元标为面积不完整。项目宏需要实际的 Liberty 及功能模型。 |

## 实测 PPA

17 位减法器，ASAP7 RVT TT，共用虚拟 1500 ps 时钟、SDC、输入输出条件。面积为各 Liberty 的报告单位。Setup／hold 数字均为 OpenSTA 最差 slack，单位 ps。下列候选均得到组合 PROVEN。

| Track | 策略 | 面积 | Setup | Hold |
| --- | --- | ---: | ---: | ---: |
| 6T | Baseline | 6.520 | 951.40 | 65.90 |
| 6T | ABC Area | 6.660 | 1019.03 | 65.90 |
| 6T | Han-Carlson | 6.718 | 977.17 | 65.90 |
| 6T | Kogge-Stone | 7.033 | 982.73 | 65.90 |
| 6T | Sklansky | 6.753 | 965.98 | 65.90 |
| 7.5T | Baseline | 8.150 | 1001.52 | 57.21 |
| 7.5T | ABC Area | 8.369 | 1086.09 | 57.21 |
| 7.5T | Han-Carlson | 8.092 | 1001.00 | 57.21 |
| 7.5T | Kogge-Stone | 8.646 | 1015.02 | 57.21 |
| 7.5T | Sklansky | 8.150 | 991.23 | 57.21 |

原版与新版原有 mapping smoke 的面积各为 13.447（6T）和 16.913（7.5T），对应的 setup／hold、WNS／TNS 相同。

组合大样例的默认映射对比 Sklansky + FA/HA 如下。候选门级仿真通过，但此处没有大样例形式证明，且候选出现 setup 违例。

| Track | 默认面积 | 候选面积 | 默认 setup | 候选 setup | 默认 hold | 候选 hold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 6T | 129.680 | 187.837 | 53.20 | -112.55 | 53.27 | 66.65 |
| 7.5T | 161.474 | 235.263 | 124.21 | -156.43 | 57.21 | 59.87 |

## 功能和边界

- 综合组合样例覆盖 8／16／32／64 位加法、17 位减法、signed／unsigned 乘法、不同宽度截断、MAC、三项 dot product、整数 FMA 和控制逻辑。RTL 与 Sklansky + FA/HA 映射后的双 track 网表在全零、全一、最大负数及 200 组随机输入下均通过。standard sweep 的 16 个大算术组合候选均完成综合和 STA，组合 SAT 在每候选 35 秒上限内均为 TIMEOUT，因此全部排除出正式推荐。门级 PASS 与 Formal 状态分别保留。
- 两种 track 的 signed 5×7 位低功耗 Booth、unsigned 5×7 位截断 Booth，四个映射网表均 PROVEN。错误的加法替代减法产生正式反例。
- 单一正边沿、同步高有效复位及使能的映射网表在 6T 和 7.5T 均得 BOUNDED_PASS（8 步）。原有 ICG／DFF 门级回归双 track PASS。
- 两种 track 的 8×8 register array 均报告 64 位。阈值 32 位并启用拒绝选项时，在生成映射网表前停止。
- 两种 track 的 ABC 匹配驱动与 3 fF 负载验证通过。RVT/LVT/SLVT 混合组选库及双 track 综合／STA 通过。实测 6T LVT／SLVT 源库中有零面积单元。排除 XOR2xp5r 变体后，又观察到 NOR3x1f 变体的面积报告缺失；对应 6T 候选仍标为面积不完整。SLVT 专项验证了单元后缀 SL 和驱动选择。
- 原版与新版 VCD／SAIF + SPEF 离线自检通过。固定样例仅用于功耗回归。另以 40 组减法输入生成候选专属门级 VCD，测得 6T baseline 总功耗 9.97 µW（无布线寄生），其他候选功耗留空。

## 文件和复现

- 核心入口：`flow.py`、`asap7_compare.py`。新模块：`arithmetic.py`、`equivalence.py`、`memory.py`、`metrics.py`、`sweep.py`，均位于技能的 `scripts/`。
- 自检输入：`assets/p0-bench/{datapath.v,tb.sv,virtual.sdc}`。文档：`README.md`、`SKILL.md` 和 `references/{asap7,formal,workflow,exploration}.md`。
- 主回归用 `bash .agents/skills/rtl-ppa/scripts/tests/benchmark.sh NEW_OUTPUT_DIR`。新 CLI 示例见 README 和 [探索参考](.agents/skills/rtl-ppa/references/exploration.md)。`git diff b0c54e7..p0-synthesis` 查看变更。
- 代码调用工具包内 Yosys 源自 0.66 的模板和 pass。未复制 ORFS 或 Yosys 源码。现有工具和单元库许可证保留。

## 后续优化：复用与验证预算

- 双 track Standard 探索仍产生 16 条 17 位减法器 PPA 记录，面积、setup 和 hold 与优化前逐项相等。4 条记录复用 OpenSTA 结果。在每 track 2 次的预算下，共启动 4 次等价验证，全部 PROVEN。
- 双 track Quick 探索使用 9 个 Liberty 面积单位作为上限。两种 track 均验证 baseline 与 ABC Area。ABC Speed 生成相同网表与功能模型，复用了 STA 和等价证据。正式的面积预算内 setup 优选均为 ABC Area。
- 大算术组合的 16 条 PPA 记录仍与优化前逐项相等。使用每 track 2 次、每次 12 秒的预算，只对两个 baseline 和两个 ABC Area 启动证明，四次均 TIMEOUT。探索榜可查看实测 PPA，正式 Pareto 为空。
- 等价回归覆盖已证明的 Booth、同步复位 BOUNDED_PASS 和失败反例。复用不跨 track，也不复用功耗活动结果。
