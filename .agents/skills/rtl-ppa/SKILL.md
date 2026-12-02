---
name: rtl-ppa
description: 在 Codex 中从 GitHub 仓库 timjiang23/rtl-ppa 获取完整 RTL/PPA 技能目录和 Debian 13 x86-64 工具链安装包。使用 Icarus Verilog 做 RTL 与门级仿真，使用 Yosys/ABC 做 ASIC 映射综合，使用 Yosys SAT 做形式验证和 RTL 等价检查，使用 OpenSTA 3.2.0 做 setup/hold、SPEF 及 VCD/SAIF 平均功耗分析。内置 ASAP7 TT（默认 6-track RVT，可选 7.5-track、LVT、SLVT）和 SKY130A HD 资源。处理 ASIC RTL 开发、回归、PPA 优化与基线对比时使用。
---

# RTL 仿真、形式验证与 PPA

跟随项目已有的源文件顺序、宏、顶层和构建命令。综合和形式验证使用 **Yosys 0.66 或更新版本**。综合使用同一安装提供的 `yosys-abc`，构建日期须为 **2026-07-09 或之后**。所有时序、SPEF 寄生分析和功耗流程统一使用 **OpenSTA 3.2.0**。使用项目自己的入口时，先核对实际调用的 `yosys -V`、`yosys-abc -q version` 或 `sta -version`。项目缺少对应入口时，使用 [flow.py](scripts/flow.py) 的独立子命令。以下示例中的 `skill_dir` 指技能目录。脚本要求 Python 3.8+。保留运行目录中的输入清单、日志和报告。

| 子命令 | 输入 | 结果 |
| --- | --- | --- |
| `toolchain` | 共享工具安装目录 | Debian 13 x86-64 的 Icarus、Yosys 0.66 配套 ABC、OpenSTA 3.2.0 和环境脚本 |
| `pdk` | 项目或共享 PDK 目录 | 离线展开默认 ASAP7 6-track RVT TT 或显式选择 SKY130A HD |
| `sim` | testbench 顶层、RTL/testbench 或 `--filelist` | `compile.log`、`sim.log`、`sim.vvp` |
| `libs` | `PDK_ROOT` 或 `--pdk-root`、`--pdk` | 默认 ASAP7 6-track RVT TT 或所选库的 Liberty 路径 |
| `synth` | RTL 顶层、可综合源文件、一个或多个 `--lib` | `mapped.v`、`mapped.json`、`mapping.json`、`area.rpt`、`synth.log`、工具版本和可选功能模型 |
| `formal` | formal harness 顶层、RTL 和断言，按需指定深度及证明模式 | `formal.ys`、`formal.log`、`version.log`，有可导出反例时生成 `counterexample.vcd` |
| `sta` | 同一顶层、门级网表、Liberty、SDC，可选 SPEF 和活动文件 | `version.log`、`sta.log`，含约束检查、setup/hold 和可选功耗 |
| `power` | 后端门级网表、Liberty、SDC、VCD 或 SAIF，建议提供 SPEF | `version.log`、`power.rpt`、`activity.rpt`、可选 `parasitics.rpt` |

## 跨项目准备环境

在 Codex 中优先使用 [GitHub 仓库](https://github.com/timjiang23/rtl-ppa) 的完整检出。已打开该仓库时，在仓库根目录设置 `skill_dir="$PWD/.agents/skills/rtl-ppa"`。在其他项目中，确认尚未检出时用 `git clone https://github.com/timjiang23/rtl-ppa.git` 获取，已有独立检出时用 `git -C <检出目录> pull --ff-only` 更新，再将 `skill_dir` 指向其中的 `.agents/skills/rtl-ppa`。该私有仓库需要有读取权限的 GitHub 连接。当前会话只提供技能正文时，从完整检出定位脚本和资源。

GitHub 检出包含 `assets/toolchain/debian13-x86_64/` 中固定的 Icarus 和 Yosys/ABC 软件包，以及内置 OpenSTA 3.2.0 和离线 PDK。检出完成后，`toolchain` 校验本地包的 SHA-256，再解包安装。使用未带本地软件包的技能副本时，`toolchain` 从固定的 Debian 快照下载同一组软件包。

复用符合上述版本要求的项目工具和项目锁定的 PDK。缺少依赖时，可在 Debian 13 x86-64 以普通用户安装到共享目录。已有旧工具链时，选择新的工具链安装路径。以下 `eda_dir` 指共享目录。

```bash
flow="$skill_dir/scripts/flow.py"
python3 "$flow" toolchain --out "$eda_dir/tools"
source "$eda_dir/tools/activate.sh"
export PDK_ROOT="$(python3 "$flow" pdk --out "$eda_dir/pdk")"
python3 "$flow" libs
```

默认离线展开 **ASAP7 6-track v26 RVT TT** 和门级模型。需要 SKY130A 时，用 `pdk --pdk sky130A` 安装到独立目录，使用 `libs --pdk sky130A` 列库。SKY130A 的额外视图和器件库可用 `pdk --pdk sky130A --profile open-pdks` 安装。不同项目复用同一目录时，重新加载工具环境并设置 `PDK_ROOT`。见 [工程参考](references/workflow.md)。

## SystemVerilog 编码规范

Act as a senior ASIC RTL design engineer. Write production-quality, synthesizable SystemVerilog for RTL implementation and PPA iterations.

- Keep RTL edits focused and preserve the cycle-by-cycle interface contract, including reset behavior, handshake semantics, and latency, unless the task explicitly changes it.
- Use concise, conventional names such as `wr_ptr`, `rd_ptr`, `cnt`, `req`, `ack`, `vld`, `rdy`, and `en`. Use paired `_q` and `_d` suffixes for registered values and their explicit next-state values. Use short, conventional parameter names such as `DW`, `AW`, and `DEPTH` where their meaning is clear.
- Keep expressions and logic compact, with clear signal widths, signedness, and priority. Add intermediate signals when they clarify intent or capture reusable logic. Align related declarations and assignments within local groups.
- Keep control and datapath easy to trace. Use the simplest structure that meets the design requirements. Introduce extra states, stages, or abstraction only when they serve a concrete purpose.
- Put cycle accuracy first. Evaluate timing and area trade-offs with synthesis and STA, and keep the implementation maintainable.
- Comment only non-obvious hardware behavior, such as a boundary case, priority rule, or cycle relationship that the code alone leaves unclear.

## 执行

1. 确认 RTL 顶层、testbench 顶层、源文件顺序、宏和 include 路径。用自检 testbench 覆盖复位、边界、延迟和回归场景，用 `$fatal(1, ...)` 传播失败。带 `--expect PASS` 时脚本还检查确切的成功行。VCD 由 testbench 通过 `$dumpfile` 和 `$dumpvars` 生成。
2. 为基线明确选择 Liberty 的 PVT 和 PDK 版本。用 `libs` 列出候选，或直接使用项目指定的文件。核对单元族、工艺角、温度、电压和库内单位。综合使用未压缩的 `.lib`。同一 PVT 角的分组库用多个 `--lib` 传入。单元库视图、门级仿真和驱动强度见 [工程参考](references/workflow.md)。
3. 使用 Yosys 建立基线，先映射触发器，再用 ABC 映射组合逻辑。默认展平并检查内部通用单元和结构问题。已有层次化流程、存储器宏或前端插件时，沿用项目的综合脚本。检查 area 报告和 cell mix，再将 `mapped.v` 送入 STA。
4. 使用真实项目 SDC。检查时钟、I/O delay、负载、输入驱动或转换时间，以及 `check_setup` 中缺失或未约束的路径。分别解读 max/setup 和 min/hold。需要按角分析时，为同一网表分别提供相应 Liberty，使用独立输出目录。
5. 对比 PPA 时固定工具版本、库角、综合选项、时序约束、分析阶段及功耗激励。记录 worst slack、WNS/TNS、关键路径、标准单元面积和功耗依据。用相同回归验证每版 RTL，对照接口和流水级延迟。对保持功能和时序契约的改写，使用 formal miter 比较基线与新实现。报告中注明寄生来源、活动覆盖率和未约束路径。

## SKY130 示例

使用显式选择的 SKY130A 安装验证工具链。将 `lib` 设为本机选定的 SKY130 HD Liberty 绝对路径。每次运行使用新的 `--out` 目录。

```bash
flow="$skill_dir/scripts/flow.py"
assets="$skill_dir/assets"
python3 "$flow" libs --pdk sky130A
python3 "$flow" sim --top tb_demo --out build/demo-sim --expect PASS \
  "$assets/demo.v" "$assets/tb_demo.sv"
python3 "$flow" synth --top demo --lib "$lib" --out build/demo-synth "$assets/demo.v"
python3 "$flow" sta --top demo --lib "$lib" --netlist build/demo-synth/mapped.v \
  --sdc "$assets/demo.sdc" --out build/demo-sta
```

用 `python3 "$flow" <子命令> --help` 查看参数。Debian 13 x86-64 的 `sta` 和 `power` 默认解包并校验内置的 OpenSTA 3.2.0。其他平台从 PATH 查找 `sta` 或 `opensta`，也可用 `--sta-bin` 指定 3.2.0。两个子命令都校验版本，并将版本写入 `version.log`。见 [工程参考](references/workflow.md)。

## 门级功耗

用 `power` 读入同一实现版本的门级网表、SDC、SPEF 和门级仿真活动。对上 DUT scope 后，检查活动与寄生覆盖率，再汇报平均 internal、switching、leakage 和 total。用 `python3 "$skill_dir/scripts/power_smoke.py" --out <新目录>` 对默认 ASAP7 跑离线自检。项目用法见 [OpenSTA 功耗参考](references/power.md)。

## ASAP7

默认使用 **6-track v26、RVT、TT**。ASAP7 的内置安装和选库只覆盖 TT。可加 `--track 7.5` 或 `--vt LVT`、`--vt SLVT` 切换 TT 库，也可重复 `--vt` 使用混合 Vt。综合和 STA 使用同一组选定的 Liberty。完整流程见 [ASAP7 工艺参考](references/asap7.md)。

用 `synth --asap7-adders` 和 `--clockgate-min-ff N` 分别试验 FA/HA 和 ICG。用 `scripts/asap7_compare.py` 对同一 RTL 与 SDC 运行两种 track，用 `scripts/asap7_mapping_smoke.py` 验证专用单元映射和逐周期门级行为。

## Yosys formal

对小型组合或单时钟 RTL，使用 `formal` 检查 harness 中的立即断言。默认运行有界模型检查（BMC），用 `--mode prove` 尝试时序归纳。按 [形式验证参考](references/formal.md) 建模初始状态、复位与合法输入，检查断言是否可触发。用共享输入的 miter 验证优化前后的 RTL，流水级不同则按接口契约对齐有效数据。

```bash
python3 "$flow" formal --top demo_formal --mode bmc --depth 8 \
  --out build/demo-bmc "$assets/demo.v" "$assets/formal_demo.sv"
python3 "$flow" formal --top demo_formal --mode prove --depth 8 \
  --out build/demo-prove "$assets/demo.v" "$assets/formal_demo.sv"
```

示例同时检查一拍 XOR 属性和新旧实现的输出等价性。可用 `--define FORMAL_INJECT_BUG` 注入可定位的差异，再用新的输出目录验证会发现反例。用项目已有的 SymbiYosys 或 EQY 任务处理覆盖、多时钟或更大规模的等价验证。
