# GPU RTL PPA Frontier 基准

基于 GitHub main `b95d7437afde0364365ce30d14bd2a9ad2a9f967`。使用内置 Yosys 0.66（`86f2ddeb`）、ABC 1.01、OpenSTA 3.2.0、Icarus 12.0、ASAP7 6T v26 和 7.5T v28 RVT TT。寄存器测试统一使用 1000 ps SDC、3 fF 输出负载、默认 ICG 和 No Sizing。Explore 每版候选上限为 8（含基线），可选 ABC delay target 为 750 ps。面积是库报告值，时间用 ps。功耗以门级活动估算，无 SPEF。逐候选数据见 [FRONTIER-RESULTS.csv](FRONTIER-RESULTS.csv)。

## ORFS 对照

复核 ORFS `58710a4b342a6f8b3e4b1a87b51def0e2121bcc6` 的 `synth.tcl`、`synth_wrap_operators.tcl` 和 `synth_wrap_operators-booth.v`。ORFS 在粗粒度综合后保留算术单元，复用 Yosys choices 与原生 Booth 生成不同架构。本流程采用同一顺序，在目标数据锥内选择单个 `$alu` 或独立 `$macc_v2`，然后回到全设计 techmap／ABC。FA/HA 仍在细粒度优化后提取，随后执行 ICG、DFF 与映射检查。没有复制上游源码或引入 OpenROAD 运行依赖。对照与限制见 [探索参考](.agents/skills/rtl-ppa/references/exploration.md#orfs-逻辑综合参考)。

## 双 Track 结果

每组面积 / setup slack / hold slack 取自 OpenSTA 和映射报告。目标前沿大小为零时，仍保留全部有效候选的 Pareto 和 Best Effort。

| Track | 模块 | 候选数 | Baseline | Best Area | Best Timing | 目标前沿大小 |
| --- | --- | ---: | --- | --- | --- | ---: |
| 6 | add64 | 6 | 87.951 / -354.46 / +52.59 | baseline · 87.951 / -354.46 / +52.59 | speed · 93.118 / +527.09 / +59.10 | 3 |
| 6 | mul24 | 5 | 265.500 / -429.68 / +61.85 | local-booth · 185.497 / -321.46 / +61.85 | area · 268.871 / -213.03 / +61.85 | 0 |
| 6 | mul32 | 5 | 402.643 / -937.18 / +61.85 | local-booth · 327.305 / -995.33 / +61.85 | area · 408.031 / -245.37 / +61.85 | 0 |
| 6 | mac24 | 4 | 297.292 / -518.22 / +61.85 | native-fa-ha · 253.377 / -358.43 / +61.85 | native-fa-ha · 253.377 / -358.43 / +61.85 | 0 |
| 6 | dot8 | 4 | 144.172 / -107.53 / +61.85 | native-fa-ha · 127.376 / -181.76 / +61.85 | area · 143.636 / -48.23 / +61.85 | 0 |
| 6 | sum4 | 4 | 53.271 / +275.60 / +53.05 | baseline · 53.271 / +275.60 / +53.05 | speed · 54.846 / +457.25 / +61.85 | 3 |
| 7.5 | add64 | 6 | 109.919 / -341.04 / +51.37 | baseline · 109.919 / -341.04 / +51.37 | speed · 116.246 / +492.95 / +52.27 | 3 |
| 7.5 | mul24 | 5 | 330.849 / -351.10 / +60.48 | local-booth · 232.201 / -579.29 / +60.48 | area · 335.442 / -135.93 / +60.48 | 0 |
| 7.5 | mul32 | 5 | 505.736 / -666.33 / +60.48 | local-booth · 408.430 / -790.68 / +60.48 | area · 513.901 / -82.64 / +60.48 | 0 |
| 7.5 | mac24 | 4 | 371.732 / -300.82 / +60.48 | native-fa-ha · 316.619 / -258.47 / +60.48 | area · 368.407 / -144.97 / +60.48 | 0 |
| 7.5 | dot8 | 4 | 181.390 / -52.78 / +60.48 | native-fa-ha · 159.126 / -136.94 / +60.48 | area · 181.113 / +44.64 / +60.48 | 1 |
| 7.5 | sum4 | 4 | 66.485 / +376.84 / +52.95 | arith-tree · 66.193 / +373.09 / +52.95 | area · 67.505 / +543.50 / +51.87 | 4 |

- 64 位局部 Prefix 命中了关键的 `q` 寄存器路径。日志同时保留局部 Han–Carlson 和旁路 16 位默认 Brent–Kung 模板。两类逻辑一起通过门级仿真。
- 24×24 和 32×32 局部 Booth 均降低面积，时序收益受 track 和位宽影响。6T 24×24 的全部候选均有 setup 违例，仍输出有效 Pareto；Best Effort 选择 ABC Area（−213.03 ps）。
- MAC 与 INT8 四路点积保留融合乘加，跳过 Booth 和对乘法无效的 `arith_tree`。四输入纯加法两种 track 都实际触发了 Yosys CSA 重写。
- 双 track 的所有 **56 个**映射候选均通过覆盖率、Liberty 审查、OpenSTA 约束检查和逐周期门级功能仿真。每个 testbench 施加 260 组输入，比较 259 个流水线输出。负 slack 计入 PPA 结果。

## RTL 前沿对比

64 位加法器的修改版显式拆为低位和高位加法，保持接口延迟。6T Explore 使用相同上限，每版实际运行 6 个候选，局部架构分别作用在各自粗粒度 ALU。下表的面积和时序可以来自不同候选。

| 指标 | 原版 | 修改版 |
| --- | ---: | ---: |
| 固定基线 setup slack | −354.46 ps | −271.20 ps |
| Best Area | 87.951 | 88.616 |
| Best Timing 的 setup slack | +527.09 ps | +455.14 ps |
| Best Timing 所在候选面积 | 93.118 | 91.905 |
| 有效面积／时序前沿点数 | 5 | 3 |

固定基线的 setup 改善 83.26 ps。两版独立探索后，原版最快方案仍快 71.95 ps，修改版最快方案面积更小。两版独立的流水线 RTL miter 通过时序归纳。Focused 的 +2000 ps 目标负例在两版均无达标方案时仍输出 Pareto 与 Best Effort。

## 功耗覆盖

64 位加法器的两组各 6 个候选均使用同一 260501 ps 门级仿真窗口，OpenSTA 直接活动覆盖率均为 100%。Baseline 的功耗最低（6T 500 µW、7.5T 568 µW），且两者均有 setup 违例。6T 低覆盖负例被拒绝（9.90%），错误网表哈希被拒绝，缺失 SDC 约束的候选未参与排名。常规 VCD／SAIF + SPEF 冒烟通过。6T 同策略的原／修改版本功耗为 500／503 µW，两个活动报告均为 100%。

## 复跑

在仓库根目录加载内置工具链后使用新的输出目录。

```bash
skill=.agents/skills/rtl-ppa
bench="$skill/assets/frontier-bench"
bash "$skill/scripts/tests/frontier.sh" build/frontier
bash "$skill/scripts/tests/frontier_power.sh" build/frontier build/frontier-power
bash "$skill/scripts/tests/benchmark.sh" build/legacy
bash "$skill/scripts/tests/rtl_first.sh" build/rtl-first
bash "$skill/scripts/tests/rtl_equivalence.sh" build/rtl-equivalence
python3 "$skill/scripts/rtl_compare.py" --profile explore --delay-ps 750 --top add64 \
  --original "$bench/datapath.sv" --revised "$bench/add_revised.sv" \
  --sdc "$bench/clock.sdc" --out build/frontier-compare
```

Formal 继续仅用于 RTL。独立等价冒烟通过组合 PROVEN、时序 8 步 BOUNDED_PASS 和延迟对齐 BMC。
