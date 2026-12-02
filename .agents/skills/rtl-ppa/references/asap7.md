# ASAP7 数字标准单元

默认基线为 **6-track v26、RVT、TT**。6-track 的六组 NLDM Liberty 为 AO、INVBUF、OA、SEQ、SIMPLE 和 CKINVDC。7.5-track v28 是可选库，包含前五组。两个系列的 RVT、LVT、SLVT 都提供离线 TT 数据。6-track 附带三种 Vt 的 TT Verilog，7.5-track 附带 RVT 的 Verilog。

- `pdk --out <目录>` 和 `libs --pdk-root <目录>` 默认均使用 ASAP7 6-track RVT TT。需要切换库时，在两个命令上使用相同的 `--track 7.5`、`--vt LVT` 或 `--vt SLVT`。为不同安装组合使用独立目录。
- 用重复的 `--lib` 将同一选择列出的全部 TT Liberty 传入综合或 STA。混合 Vt 时重复 `--vt`。需要其他工艺角、CCS 或 LEF/GDS 时，使用项目固定的库和物理平台。
- 使用 ASAP7 工艺角对应的时序库，检查 Liberty 的实际单位、温度和电压。示例 SDC 显式设置 ps 和 fF。面积报告使用所选 Liberty 的 `area` 定义。要比较跨工艺 PPA，统一时间、负载和面积口径，再记录布局阶段、时钟和寄生假设。
- LVT 与 SLVT 的门级功能模型从所选 Liberty 生成。Icarus 门级功能仿真使用 `synth --functional-models` 生成的零延时模型。原始 Verilog 时序模型保留给支持相应 `specify` 检查和 SDF 的仿真器。由 Liberty 生成的模型用于功能检查，仿真时检查映射网表中每种单元都有可用模型。
- 仿真 RTL 和运行 formal miter 时，沿用同一份和工艺无关的 RTL、输入约束与延迟契约。数字基线验证可直接使用本技能的 `demo.v`、`tb_demo.sv` 和 `formal_demo.sv`。

## 可复现示例

先准备 Icarus、Yosys/ABC 和 OpenSTA 3.2.0。以下示例使用 Bash，`eda_dir` 指可复用的安装目录，`skill_dir` 指技能目录。

```bash
flow="$skill_dir/scripts/flow.py"
assets="$skill_dir/assets"
asap_root=$(python3 "$flow" pdk --out "$eda_dir/asap7-6t-rvt-tt") || exit 1
paths=$(python3 "$flow" libs --pdk-root "$asap_root") || exit 1
mapfile -t libs <<< "$paths"
lib_args=()
for lib in "${libs[@]}"; do lib_args+=(--lib "$lib"); done

python3 "$flow" synth --top demo --out build/asap7-tt-synth \
  "${lib_args[@]}" --functional-models "$assets/demo.v"
python3 "$flow" sta --top demo --out build/asap7-tt-sta \
  "${lib_args[@]}" --netlist build/asap7-tt-synth/mapped.v --sdc "$assets/demo-asap7.sdc"
python3 "$flow" sim --top tb_demo --out build/asap7-gate-sim --expect PASS \
  build/asap7-tt-synth/cells.functional.v build/asap7-tt-synth/mapped.v "$assets/tb_demo.sv"
```

## 6-track 与 7.5-track 对比

用同一套工具、RTL、SDC 和 Vt 比较两种 track。脚本在新目录内分别展开两套 PDK，保留综合和 STA 日志。结果 `comparison.json` 包含 Liberty 面积、setup/hold 的 worst slack、WNS/TNS 和单元计数。时序数值按各组 `sta.log` 的报告单位解读，无受约束路径时指标可能缺省。物理 PPA 使用各自的物理视图。

```bash
python3 "$skill_dir/scripts/asap7_compare.py" --top demo \
  --sdc "$skill_dir/assets/demo-asap7.sdc" --out build/asap7-ab "$skill_dir/assets/demo.v"
```

## FA/HA、ICG 与 ABC

- `synth --arith-tree` 单独启用 Yosys 粗粒度算术树。独立的 `--asap7-adders` 在通用门优化后提取 FA/HA，再映射到 6T 的 FAxp33 或 7.5T 的 FAx1，以及对应 Vt 的 HAxp5。对含常数的位片先简化，普通两输入加法仍可能保留前缀网络。用 `mapping.json` 核对实际实例。
- ASAP7 默认用 4 个触发器作为 ICG 阈值。`synth --clockgate-min-ff N` 可调整阈值，让 Yosys 在 DFF 映射前根据 Liberty 为符合条件的共享使能组插入 ICG。检查 `synth.log` 的转换数量、门级功能和 OpenSTA 的门控检查。用 `--no-clockgate` 禁用。扫描使能与 DFT 策略由项目决定。
- `--abc-strategy default` 沿用普通映射策略。`area` 试验 ABC 面积优先映射。`speed` 使用一轮参考 ORFS 的结构选择，再以 `--abc-delay-ps` 做目标映射。按综合与 STA 报告比较取舍。
- `--abc-driver CELL --abc-load-ff N` 成对指定输入驱动和输出负载，可用于 `default` 或 `speed`。按 track 与 Vt 选当前库中的 buffer，例如 `BUFx2_ASAP7_6t_R`。负载单位为 fF。启用 ABC 尺寸优化时，6T 流程排除四个缺少完整输出时序弧的 NOR 变体。实际项目的 I/O 约束独立写在 SDC 中。
- 6T v26 TT SIMPLE 的已知 SHA-256 匹配后，综合和 OpenSTA 读取去掉多余闭括号的副本，保留原始库、数值表和修复日志。OpenSTA 仍可能报告源库时序弧告警，检查实际分析路径。
- `mapping.json` 给出顶层实例总数、Liberty 匹配数量、覆盖率、非 Liberty 实例和实际 Vt 使用量。综合后为零单元时，覆盖率记为 `null`。
- 运行 `python3 "$skill_dir/scripts/asap7_mapping_smoke.py" --out build/asap7-mapping` 检查两种 track 的 FA/HA、ICG、DFF 映射、setup/hold 和门级功能。自检覆盖正负边沿、同步复位和共享使能，ICG 使用对应单元的零延时模型。

## 混合 Vt

```bash
vt_args=(--vt RVT --vt LVT --vt SLVT)
asap_root=$(python3 "$flow" pdk "${vt_args[@]}" \
  --out "$eda_dir/asap7-mixed") || exit 1
python3 "$flow" libs --pdk-root "$asap_root" "${vt_args[@]}"
```

6-track 混合 Vt 列出 18 个 TT 文件，7.5-track 列出 15 个。把所选库组一并传给综合和 STA。用 `synth --asap7-primary-vt RVT` 固定 DFF、ICG 和专用加法器的 Vt，同时让 ABC 从全部所选组合库选型。A/B 脚本对应选项为 `--primary-vt`。先用 RVT 建立基线，再逐个加入 LVT 或 SLVT。核对 `mapping.json` 的 Vt 实例数，并用同一 SDC 和活动比较 setup/hold 与漏电。

参考 [ASU ASAP7 PDK](https://asap.asu.edu/) · [OpenROAD-flow-scripts ASAP7](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/95bfc77c9e323a71ce5b57c03cfae6a17fd098d8/flow/platforms/asap7)。

6-track 来源 [OpenROAD ASAP7 6-track v26](https://github.com/The-OpenROAD-Project/asap7sc6t_26/tree/390b49923f5e9acb4f0a945c2590c5627c89bcdb)。

跨 track 比较支持 `--adder-arch`、`--mul-arch`、重复的 `--dont-use` 和 `--abc-load-ff`。给出负载时，按 track、同一 Vt 和 `--abc-driver-strength` 构造 BUFx 驱动单元名称，默认 x2。检查实际库中存在对应单元。报告保留每组单位及约束完整性。

6T 内置 v26 LVT／SLVT 的 SIMPLE 库中，`NOR3x1f` 和 `XOR2xp5r` 的面积为零。流程对原始包哈希匹配的库禁用这四个映射单元，并在 `liberty-audit.json` 记录排除项。Liberty 的面积和时序数据原样保留。
