# 算术映射与 PPA 探索

- `synth --adder-arch default|brent-kung|han-carlson|kogge-stone|sklansky`。默认走 Yosys 原生 Brent–Kung。其他架构引用已安装 Yosys 0.66 的 `+/choices/` 模板，覆盖适用的 `$alu/$lcu`。显式选了前缀架构但日志没有实际模板命中时，综合返回错误。
- `--mul-arch default|base|booth|booth-lowpower`。base 使用保留 alumacc 融合的原生流程。Booth 两种模式先检查宽度和运算依赖；检测到乘积供其他算术单元使用时拒绝，以免提前拆开 MAC 和 dot product。低功耗模式要求两个操作数均为 signed。显式开启的 Booth 必须在日志中覆盖检查过的乘法器。
- `--asap7-adders` 可与前缀选项配合。`--arith-tree` 独立控制粗粒度算术树优化。`--asap7-adders` 在通用门优化后调用 `extract_fa` 再映射到原生单元，前缀模板处理适用的进位网络。全局架构选择与粗粒度运算器清单可用。逐运算器封装、局部架构替换及独立算术模块映射留待后续。
- `--dont-use PATTERN` 可重复，传给 DFF、ICG 和 ABC，并检查最终网表。6T 已知兼容修复与 ABC sizing 排除项仍由统一综合入口执行。

## Sweep

先跑 `sweep.py --profile normal`（默认）。最多运行一次综合和一次 STA。每次固定一个 track，默认 6T。显式用 `--track 7.5` 和重复 `--vt` 切换库；跨 track 检查用 `asap7_compare.py`。

- Focused 最多 4 个候选，含基线。有效基线达到 setup、hold 和面积目标时即停止。
- Explore 最多 8 个候选，含基线。基线通过有效性检查后，再按关键路径和算术结构挑选。
- 优先读 OpenSTA 最差 setup 端点，若它是输出端口，就在粗粒度 Yosys 网表向前追踪到寄存器边界。有宽进位才试 Prefix，检测到融合或多操作数乘加才试 CSA，只有符合静态条件的独立乘法才尝试 Booth。原生 FA/HA 是 Explore 的算术备选。关键端点是内部寄存器时，可以用 `--critical-signal NET` 指定已核实的粗粒度 RTL 网线，也可只试 ABC。
- `--min-setup-slack` 和 `--min-hold-slack` 按 OpenSTA 报告单位解释，默认 0。`--area-budget` 使用库的面积单位。`--delay-ps` 给出一个候选 ABC Speed 目标，约束达标以 OpenSTA 为准。
- 默认 ASAP7 ICG 最小共享使能组为 4 个触发器。`--no-clockgate` 显式关闭。ABC 使用 driver/load 时也默认不追加 buffer/upsize/dnsize。只在单次综合诊断需要时用 `synth --abc-sizing`，它需要同次 driver/load。较早的 `quick`、`standard`、`exhaustive` 已由三种新 profile 取代。

`rtl_compare.py` 在相同策略、库哈希、SDC、工具版本和报告单位下分别跑原版与修改版 RTL，仅对通过审查的两版输出 PPA 差值。先用关键路径定位 RTL 结构，例如避免隐式位宽扩展、减少长优先链和重复解码，保持复位、使能和延迟契约，再考虑映射开关。Formal 独立检查功能契约。

可选 `--activity-manifest activity.json`。声明共同 workload 与窗口，并为每个候选提供该网表自己的已裁剪活动文件，例如：

```json
{"workload":"same vectors","window":"100-900ns","candidates":{"baseline-6":{"format":"vcd","path":"baseline.vcd","scope":"tb/dut"}}}
```

Power 子命令检查活动是否成功标注。文件与网表的对应关系及相同的测量窗口由调用者准备。未提供活动的候选功耗为空。功耗 Pareto 仅计算有功耗证据的有效候选。面积分项根据 ASAP7 单元类别和 Yosys 四舍五入的 per-cell 面积列估算。ICG 计入时序单元类别；memory logic 面积记为 N/A。

## 上游

使用 Debian Yosys 0.66 包中现有的 choices、alumacc、arith_tree 和 booth，版本提交为 `86f2ddebce7e98ce7cacc27e8a5c14cb53b51b51`。通过 Yosys 原接口加载模板，未复制 Yosys 或 ORFS 源文件。ORFS 的包装思路仅作参考；工具发行许可随原包。

给定 `--abc-load-ff` 时，候选统一使用对应 Vt 和驱动等级的 buffer。Focused 或 Explore 需要同时给出一个 `--delay-ps`。与 driver/load 不兼容的 Area 候选会跳过。

同一 track 的字节完全相同的网表复用 STA，来源写在 `sta_reused_from`。活动标注功耗逐候选运行。

## ORFS 逻辑综合参考

已核对 [synth.tcl](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/58710a4b342a6f8b3e4b1a87b51def0e2121bcc6/flow/scripts/synth.tcl)、同版 `synth_preamble.tcl`、`synth_wrap_operators.tcl`、`synth_wrap_operators-booth.v`、ASAP7 的 `cells_adders_R.v` 和 ABC 脚本。流程采用粗粒度运算优化、通用 techmap、可选门级 FA/HA 提取和清理、可选 clockgate、DFF 映射，再运行 ABC。ORFS 包装和 ABC9 operator swapping 依赖更广的调度，本技能继续用已验证的全局 Yosys choices。粗粒度 Booth 截断保护和保留 MACC fusion 的检查继续生效。

ABC Speed 参考 ORFS 的结构选择顺序，运行一轮以限制时间。Area 保留 Yosys/ABC 的 `&nf -a`，实测 ORFS 的 `map -B 0.9` 在当前 6T Liberty 上触发 `Delay > 0` 断言。ABC Driver/Load 保留。6T sizing exclusions 在显式 sizing 时应用。默认 ABC 和算术树路径沿用原有行为，ICG 默认对已识别的 ASAP7 SEQ 库启用。
