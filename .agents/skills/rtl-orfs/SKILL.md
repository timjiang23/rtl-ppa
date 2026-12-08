---
name: rtl-orfs
description: 使用项目流程或 OpenROAD Flow Scripts（ORFS）完成 SystemVerilog 严格语法与 lint 检查、ASIC RTL 综合、综合网表时序与面积评估、VCD/SAIF 驱动的综合后平均功耗，以及用 Yosys SAT 验证 RTL 属性和修改前后的等价性。用于 SystemVerilog 开发、功能回归和 PPA 对比。 支持基于本地 Synopsys DC/目标库反馈的逐级时序与面积校准和候选重排。
---

# RTL / ORFS

以项目现有的顶层、文件列表及顺序、宏、参数、库、时钟约束和验证入口为准。保持逐周期接口约定、复位、握手与延迟，除非任务明确变更。默认只走到综合，不进入 floorplan、placement、CTS 或 routing。

## 综合前：严格语法与 lint（必过）

1. 在综合前检查本次要比较的每个 RTL 版本，交付前对最终版本重跑。优先用项目现有的严格 lint；没有时用 Verilator 执行 SystemVerilog 解析、顶层展开和 lint。使用与综合相同的 RTL 文件顺序、顶层、include、define、参数及必要的 IP 接口声明；检查本次实际交付的配置，不用单文件解析代替完整展开。
2. 在项目工作目录运行，例如 `verilator --lint-only --sv -Wall --top-module "$top" -f "$filelist"`。文件清单应包含项目的源文件、include 和宏；若综合有顶层参数覆盖，按工具要求传入同样的值（Verilator 用 `-GNAME=value`）。记录版本、命令、退出码和日志。
3. **语法或展开错误、未豁免 warning 都阻止进入综合及交付。** 尤其修复位宽截断或扩展、符号不匹配、隐式网线、端口漏接、未驱动或多驱动、组合环路、意外 latch 和不完整赋值。不用 `-Wno-fatal`、全局关警告或额外黑盒来凑通过。确有意图或无法改动的依赖，只接受按诊断类别和位置限定、带理由的项目豁免；不为语法/展开错误开豁免。现有入口若只打印 warning，也要检查日志，不能仅凭退出码放行。
4. 缺少工具、依赖或前端不支持时，尝试项目批准的兼容前端；仍无法完整检查就标为「lint 未完成」，不要把综合、仿真或 formal 当作替代，也不要报告通过。

## 综合与比较

1. 优先使用项目已有入口；没有时，在可用且固定版本的 ORFS 环境中配置 `DESIGN_CONFIG`。不要复制 ORFS 的内部 Tcl 或另建一套综合流程。
2. 沿用项目 PDK、Vt 和角。没有项目指定时，新 ASAP7 基准使用 ORFS 原生 7.5T RVT TT：`PLATFORM=asap7`、`ASAP7_USE_VT=RVT`、`CORNER=TC`。不要依赖 ORFS 的默认角。6T 仅用于项目明确指定或复现旧结果；迁移时重跑 7.5T 基线。
3. 使用真实的 `DESIGN_NAME`、有序 `VERILOG_FILES`、`SDC_FILE`，以及项目需要的 include、define 和参数。用绝对路径，或遵循项目自己的路径约定。先检查实际工具和 ORFS 版本、有效 Liberty 与约束。分别保留基线和候选的结果，必要时使用不同 `FLOW_VARIANT`。
4. `make -C "$ORFS_ROOT/flow" DESIGN_CONFIG="$config" synth` 生成 `1_2_yosys.v`；`synth-report` 依赖综合并生成综合后报告（通常为 `1_Post_synthesis.rpt`）。检查 setup/hold、WNS/TNS、关键路径、单元面积、未约束路径和库的单位；缺失的数据不要猜。基线和候选使用同样的库、工具、约束、阶段及评估规则，并留存实际命令、版本、输入及报告。
5. 模型根据关键路径和单元构成决定要试的候选、预算和停止条件；不设置固定候选集或 sweep。做归因时一次只改变一个因素。优先做有针对性的 RTL 修改，先保留可比较的基线，不把工艺库或分析阶段的差异当成 RTL 改进。

## 可选：本地 DC 校准

有本地 DC 反馈或明确要求对照目标工艺时，先读 [dc-correlation](references/dc-correlation.md)。每次回传先追加到项目私有反馈记录；新任务或下一轮选候选前先读取并引用相关记录，用匹配的 A/B 数据逐级归因、预估 DC 收益并重排候选。只跑云端代理与本地目标库两侧，不加跑 DC + ASAP7。缺少配对证据时标为未校准；不要修改 ORFS 原始结果或把预测当作本地验收。没有 DC 反馈且未要求校准时，照常执行 ORFS。

## 综合后平均功耗

优先用**与报告网表匹配**的 VCD 或 SAIF。用项目门级仿真入口（没有时可用兼容的仿真器和同库的功能模型）在相同激励、频率、复位/空闲处理及统计窗口下，对每版综合网表分别生成活动文件。ORFS 读取活动，不负责生成活动文件。

```bash
make -C "$ORFS_ROOT/flow" DESIGN_CONFIG="$config" synth-report \
  VCD_FILE="$vcd" POWER_FILE_SCOPE=tb/dut
```

SAIF 则传 `SAIF_FILE="$saif"`，不要同时传两种格式。保持和生成综合网表相同的设计配置和 variant。检查日志中的活动标注、DUT scope、时钟、关键节点和覆盖率；零标注或覆盖不足时不要把结果作为工作负载功耗。报告 internal、switching、leakage、total，并注明这是无布线提取寄生的综合后估算。没波形时可单报默认活动粗估，不能与波形驱动结果混作同口径比较。

## 功能回归与等价验证

运行项目的功能回归。有意改变行为时验证新规格；如果声称保持功能和周期行为，交付前必须尝试等价检查，不把综合通过或仿真通过当成证明。优先用项目已有 formal/等价入口；没有时，对可支持的小型组合或单时钟设计，用 Yosys SAT 构建共享输入的 miter，比较观察点并对齐复位、初始状态、有效数据与周期延迟。明确合法输入约束并检查假设不互相矛盾、有效路径可达。不要通过过度约束消除真实失败。更复杂的设计使用合适的项目 formal 工具。RTL 与门级网表等价需要可解析的单元功能模型，不能用黑盒冒充证明。

有界检查通过标为「N 步无反例」；只有归纳或其他无界证明成功，才标为「在所列假设下已证明等价」。保留反例或日志，报告超时、缺依赖、不支持的单元或其他未完成原因。ORFS 综合的结构检查和后端 LEC 不替代这一步。

## 上游接口

- [ORFS Makefile](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/Makefile)
- [ORFS 综合报告](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/scripts/synth_metrics.tcl)
- [ORFS 功耗与活动标注](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/scripts/report_metrics.tcl)
- [Yosys SAT](https://github.com/YosysHQ/yosys/blob/main/passes/sat/sat.cc)
