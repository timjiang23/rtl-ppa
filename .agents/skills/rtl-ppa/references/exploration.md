# 算术映射与 PPA 探索

- `synth --adder-arch default|brent-kung|han-carlson|kogge-stone|sklansky`。默认走 Yosys 原生 Brent–Kung。其他架构引用已安装 Yosys 0.66 的 `+/choices/` 模板，覆盖适用的 `$alu/$lcu`。显式选了前缀架构但日志没有实际模板命中时，综合返回错误。
- `--mul-arch default|base|booth|booth-lowpower`。base 使用保留 alumacc 融合的原生流程。Booth 两种模式先检查宽度和运算依赖；检测到乘积供其他算术单元使用时拒绝，以免提前拆开 MAC 和 dot product。低功耗模式要求两个操作数均为 signed。显式开启的 Booth 必须在日志中覆盖检查过的乘法器。
- `--asap7-adders` 可与前缀选项配合。`--arith-tree` 独立控制粗粒度算术树优化。`--asap7-adders` 在通用门优化后调用 `extract_fa` 再映射到原生单元，前缀模板处理适用的进位网络。全局架构选项可用于独立实验。Explore 可以通过 `synth --local-adder CELL ARCH` 映射单个粗粒度 `$alu`，或通过 `--local-booth CELL` 映射一个独立 `$macc_v2` 乘积。由已有 Yosys choices 和 Booth Pass 实现。
- `--dont-use PATTERN` 可重复，传给 DFF、ICG 和 ABC，并检查最终网表。6T 已知兼容修复与 ABC sizing 排除项仍由统一综合入口执行。

## Sweep

先跑 `sweep.py --profile normal`（默认）。最多运行一次综合和一次 STA。每次固定一个 track，默认 6T。显式用 `--track 7.5` 和重复 `--vt` 切换库；跨 track 检查用 `asap7_compare.py`。

- Focused 最多 4 个候选，含基线。有效基线达到 setup、hold 和面积目标时即停止。
- Explore 最多 8 个候选，含基线。基线通过有效性检查后，再按关键路径和算术结构挑选。
- 使用 OpenSTA JSON 路径，先看最差 setup，再尝试可追溯的寄存器到寄存器路径。将映射 DFF 的 Q 别名关联到粗粒度 D 位，并在可识别 launch 时限制数据锥。Explore 选择最靠近 capture 的适用运算器，保留其余逻辑的默认结构与全局 ABC。遇到不可定位的别名可用 `--critical-signal NET`，或让流程只尝试 ABC。数据锥是位宽感知的端点回溯，跨粗粒度算术单元采用保守依赖，运算器排序属于启发式。
- Booth 仅用于符合条件的独立乘积。MAC、Dot Product 继续通过 `alumacc` 融合。CSA 仅在捕获锥中识别到至少三项纯加法的 `$macc_v2` 时入选；若综合日志未出现实际重写，从排名剔除。后提取 FA/HA 是另一项独立策略。
- `--min-setup-slack` 和 `--min-hold-slack` 按 OpenSTA 报告单位解释，默认 0。`--area-budget` 使用库的面积单位。`--delay-ps` 给出一个候选 ABC Speed 目标，约束达标以 OpenSTA 为准。
- 默认 ASAP7 ICG 最小共享使能组为 4 个触发器。`--no-clockgate` 显式关闭。ABC 使用 driver/load 时也默认不追加 buffer/upsize/dnsize。只在单次综合诊断需要时用 `synth --abc-sizing`，它需要同次 driver/load。较早的 `quick`、`standard`、`exhaustive` 已由三种新 profile 取代。

## RTL 前沿比较

`rtl_compare.py --profile focused|explore` 在固定工具版本、有效 Liberty 哈希、SDC、ICG／sizing 配置、报告单位和候选规则／上限下，为原版和修改版分别运行候选。两个版本可以选到不同算术结构或以不同 ABC 策略取胜。Normal 只做固定基线对照。报告同时保留基线差值、两版前沿、Best Area、Best Timing、Best Effort 和有效 Best Power。Best Timing 按 setup、hold 再按面积排列。Best Effort 优先让最大 setup／hold 目标缺口最小，再比较两项缺口之和与面积预算超额。有效候选可以有负 slack；单独的目标前沿只包含满足所有指定目标的候选。

可选 `sweep.py --activity-manifest activity.json`。让同一工作负载覆盖同一窗口。为每个候选从其门级网表生成已裁剪活动文件，并记下 `summary.json` 中的 `netlist_sha256`。

```json
{"workload":"same vectors","window":"100-900ns","candidates":{"baseline-6":{"format":"vcd","path":"baseline.vcd","scope":"tb/dut","netlist_sha256":"<mapped.v 的 SHA-256>"}}}
```

OpenSTA 输出直接标注 pin 覆盖率。排名默认要求 80%（`--min-activity-percent` 可调），同时核对网表哈希和有效 Liberty。使用 `rtl_compare.py --original-activity FILE --revised-activity FILE` 时，功耗差值要求两边所有有效候选均有合格活动，且 workload、窗口和活动格式一致。工作负载和裁剪窗口由调用者提供。缺少合格活动时 Best Power 为空或仅反映有实测值的子集。

面积分项根据 ASAP7 单元类别和 Yosys 舍入后的单元面积列估算。ICG 计入时序面积，memory logic 面积记为 N/A。6T v26 原始 TT 库的部分单元族标注 0 °C、部分为 25 °C；审查记录这些差异，比较固定相同库哈希。


## 上游

使用 Debian Yosys 0.66 包中现有的 choices、alumacc、arith_tree 和 booth，版本提交为 `86f2ddebce7e98ce7cacc27e8a5c14cb53b51b51`。通过 Yosys 原接口加载模板，未复制 Yosys 或 ORFS 源文件。ORFS 的包装思路仅作参考；工具发行许可随原包。

给定 `--abc-load-ff` 时，候选统一使用对应 Vt 和驱动等级的 buffer。Focused 或 Explore 需要同时给出一个 `--delay-ps`。与 driver/load 不兼容的 Area 候选会跳过。

同一 track 的字节完全相同的网表复用 STA，来源写在 `sta_reused_from`。活动标注功耗逐候选运行。

## ORFS 逻辑综合参考

已核对 [synth.tcl](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/58710a4b342a6f8b3e4b1a87b51def0e2121bcc6/flow/scripts/synth.tcl)、同版 `synth_preamble.tcl`、`synth_wrap_operators.tcl`、`synth_wrap_operators-booth.v`、ASAP7 的 `cells_adders_R.v` 和 ABC 脚本。流程采用粗粒度运算优化、通用 techmap、可选门级 FA/HA 提取和清理、可选 clockgate、DFF 映射，再运行 ABC。沿用 ORFS 在粗粒度算术优化完成后再选架构的顺序。局部前缀映射复用同一 Yosys choices，独立乘积复用 Yosys 0.66 对 `$macc_v2` 的原生 Booth；其余逻辑继续全局优化。

ABC Speed 参考 ORFS 的结构选择顺序，运行一轮以限制时间。Area 保留 Yosys/ABC 的 `&nf -a`，实测 ORFS 的 `map -B 0.9` 在当前 6T Liberty 上触发 `Delay > 0` 断言。ABC Driver/Load 保留。6T sizing exclusions 在显式 sizing 时应用。默认 ABC 和算术树路径沿用原有行为，ICG 默认对已识别的 ASAP7 SEQ 库启用。
