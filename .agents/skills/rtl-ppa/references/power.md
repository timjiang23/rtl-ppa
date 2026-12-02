# 用 OpenSTA 评估门级平均功耗

## 准备输入

- 使用同一实现版本的门级 Verilog、SDC 和 SPEF。做布线后评估时，从路由、提取和时序流程取得一致的最终文件。顶层和实例名在网表、约束、寄生与活动之间对齐。
- 给每个实际实例提供同一分析角下的 Liberty 功耗模型。ASAP7 按 track、Vt 和 TT 选择完整库组。重复 `--lib` 传入所用单元库。核对 SRAM 等宏是否有功耗模型。
- 用同一份网表做门级功能或时序仿真。在代表性工作负载下为 DUT 导出 VCD 或 SAIF，选定统计窗口。报告中记录模式、工作频率、窗口、业务量与是否包含复位或空闲。检查仿真时钟周期和 SDC 一致。零延时仿真适合快速比较。需要观察传播延迟引起的毛刺时，使用支持相应 SDF 和模型的门级时序仿真。
- 功耗分析和离线自检固定使用 OpenSTA 3.2.0。Debian 13 x86-64 默认解包并校验内置版本，其他平台从 PATH 查找。也可用 `--sta-bin` 指定 3.2.0 可执行文件。版本在运行前校验并写入 `version.log`。

## 执行

```bash
flow="$skill_dir/scripts/flow.py"
paths=$(python3 "$flow" libs --pdk-root "$asap_root") || exit 1
mapfile -t libs <<< "$paths"
lib_args=()
for lib in "${libs[@]}"; do lib_args+=(--lib "$lib"); done

python3 "$flow" power --top top \
  "${lib_args[@]}" --netlist postroute.v --sdc postroute.sdc --spef postroute.spef \
  --activity-vcd activity.vcd.gz --scope tb/dut --out build/postroute-power
```

按实际仿真层次设置 `--scope`，用斜杠分隔。SAIF 用 `--activity-saif activity.saif` 替换 VCD 参数。两种输入均支持 gzip 压缩。若只做无布线寄生的预估，可省略 `--spef`，报告会注明。

加载随技能提供的 6-track v26 TT SIMPLE 时，综合与 OpenSTA 使用经过 SHA-256 匹配的兼容副本，去掉原文件最后一个单元之前多余的闭括号。功耗和时序表保持原值，当前运行的 `liberty-compat.log` 记录输入和副本路径。

## 离线自检

```bash
python3 "$skill_dir/scripts/power_smoke.py" --out build/asap7-power-smoke
```

自检从空目录展开默认 6-track RVT TT，使用随附的小门级网表、VCD、SAIF 和与网表匹配的合成寄生样例。自检对两种活动格式都检查 SPEF 覆盖和正的总功耗，单独保留两份报告。样例 SPEF 用于验证流程，项目的布线后功耗使用项目实际提取的 SPEF。

## 读取结果

- 先检查 `activity.rpt` 中已标注和未标注的引脚计数。流程要求至少有一个引脚已标注。重点检查时钟与关键实例的活动覆盖。未标注节点可能使用传播或默认活动。零标注、层次错误或覆盖不足时，先修复活动文件或 scope。
- 提供 SPEF 时检查 `parasitics.rpt` 中未标注及部分标注的驱动端。结合 `sta.log` 确认名称匹配和关键网络的覆盖。
- `power.rpt` 给出平均 internal、switching、leakage、total 和逻辑分类。按报告的 Watts 表头解释数值。保留 `version.log`、`inputs.json` 和 `sta.log` 以复制实验。对比 RTL 时保持负载、频率、统计窗口、PVT 和设计阶段一致。可用平均功耗 × 窗口时长 ÷ 完成的有效操作数估算每次操作的能量。
- 该流程报告活动驱动的平均功耗。瞬时峰值、毛刺能量和多电压域功耗签核使用项目专用流程。OpenSTA 的命令和报告定义见 [OpenSTA 命令参考](https://opensta.readthedocs.io/en/latest/Commands/)。
