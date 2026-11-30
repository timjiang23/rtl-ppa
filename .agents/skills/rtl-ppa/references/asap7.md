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

为第二组运行在 `pdk` 和 `libs` 上都加 `--track 7.5`，选择新的 PDK 和运行目录。固定 RTL、SDC、工具版本及 Vt，先比较 TT 下的映射面积和关键路径。比较物理 PPA 时，分别使用对应系列的物理视图。

## 混合 Vt

```bash
vt_args=(--vt RVT --vt LVT --vt SLVT)
asap_root=$(python3 "$flow" pdk "${vt_args[@]}" \
  --out "$eda_dir/asap7-mixed") || exit 1
python3 "$flow" libs --pdk-root "$asap_root" "${vt_args[@]}"
```

默认 6-track 混合 Vt 列出 18 个 TT 文件。使用 `--track 7.5` 会列出 15 个 TT 文件。把所选的一整组传给综合。ABC 可从提供的组合单元中选择，映射结果取决于优化目标和库，复核各 Vt 的实例数、漏电和 setup/hold。对路后关键路径做选择性换 Vt 时，沿用项目的物理优化流程。

参考 [ASU ASAP7 PDK](https://asap.asu.edu/) · [OpenROAD-flow-scripts ASAP7](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/95bfc77c9e323a71ce5b57c03cfae6a17fd098d8/flow/platforms/asap7)。

6-track 来源 [OpenROAD ASAP7 6-track v26](https://github.com/The-OpenROAD-Project/asap7sc6t_26/tree/390b49923f5e9acb4f0a945c2590c5627c89bcdb)。
