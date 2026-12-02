# 算术映射与 PPA 探索

- `synth --adder-arch default|brent-kung|han-carlson|kogge-stone|sklansky`。默认走 Yosys 原生 Brent–Kung。其他架构引用已安装 Yosys 0.66 的 `+/choices/` 模板，覆盖适用的 `$alu/$lcu`。显式选了前缀架构但日志没有实际模板命中时，综合返回错误。
- `--mul-arch default|base|booth|booth-lowpower`。base 使用保留 alumacc 融合的原生流程。Booth 两种模式先检查宽度和运算依赖；检测到乘积供其他算术单元使用时拒绝，以免提前拆开 MAC 和 dot product。低功耗模式要求两个操作数均为 signed。显式开启的 Booth 必须在日志中覆盖检查过的乘法器。
- `--asap7-adders` 可与前缀选项配合。FA/HA 处理压缩树，前缀模板处理适用的进位网络。全局架构选择与粗粒度运算器清单可用。逐运算器封装、局部架构替换及独立算术模块映射留待后续。
- `--dont-use PATTERN` 可重复，传给 DFF、ICG 和 ABC，并检查最终网表。6T 已知兼容修复与 ABC sizing 排除项仍由统一综合入口执行。

## Sweep

日常 RTL 修改先用 `flow.py synth` 与 `flow.py sta` 得到基线。需要达到明确目标时，选 `--profile focused`。每 track 的有效基线达到目标即停止，只在未达标时额外综合一次 ABC Area。给出 `--abc-load-ff` 时改用 ABC Speed 并要求一个 `--delay-ps`。面积上限由 `--area-budget` 指定，setup 与 hold 裕量阈值由 `--min-setup-slack` 和 `--min-hold-slack` 指定，按 OpenSTA 报告的时间单位解释，默认均为 0。无有效 STA 或完整面积时停止，先检查报告。

只有符合目标的网表才进入等价验证。已证明的达标项写入 `focused_recommendation`。如仍未达标，先检查关键路径或面积瓶颈，再决定是否扩大探索。Prefix、Booth 和原生 FA/HA 用于算术瓶颈专项；MAC 与 dot product 优先保留原生融合。

`sweep.py` 复用 `flow.py` 和 `equivalence.py`。quick 测默认、面积、速度；standard 增加前缀、FA/HA 和门控备选；exhaustive 增加有界组合。重复 `--track` 选择对比库，以重复的 `--vt` 选择混合库。所有候选复用同一 RTL 和 SDC。Pareto 按 track 分组，要求 Liberty 映射完整、setup/hold 报告有效及形式 PROVEN。相同条件下可能有多个相同成本的方案。

可选 `--activity-manifest activity.json`。声明共同 workload 与窗口，并为每个候选提供该网表自己的已裁剪活动文件，例如：

```json
{"workload":"same vectors","window":"100-900ns","candidates":{"baseline-6":{"format":"vcd","path":"baseline.vcd","scope":"tb/dut"}}}
```

Power 子命令检查活动是否成功标注。文件与网表的对应关系及相同的测量窗口由调用者准备。未提供活动的候选功耗为空。功耗 Pareto 仅计算有功耗证据的有效候选。面积分项根据 ASAP7 单元类别和 Yosys 四舍五入的 per-cell 面积列估算。ICG 计入时序单元类别；memory logic 面积记为 N/A。

## 上游

使用 Debian Yosys 0.66 包中现有的 choices、alumacc、arith_tree 和 booth，版本提交为 `86f2ddebce7e98ce7cacc27e8a5c14cb53b51b51`。通过 Yosys 原接口加载模板，未复制 Yosys 或 ORFS 源文件。ORFS 的包装思路仅作参考；工具发行许可随原包。

可重复 `--delay-ps` 加入更多延迟目标。给定 `--abc-load-ff` 时，每个 track 的候选统一使用对应 Vt 和驱动等级的 buffer，跳过不支持驱动／负载约束的 area 策略。用 `--formal-cycles N --clock clk --reset rst` 启用同一时钟模型下的有界检查，结果仍保留为独立状态。

### 控制验证预算

- `--formal-limit N` 限制每个 track 的独立等价运行数，包含基线。综合和 OpenSTA 先完成。优先验证基线、带测量功耗的候选、面积预算内最快的候选，以及满足时序的最快和最小面积候选。其后按实测面积、setup 和 hold 的 Pareto 结果排序。
- `--formal-timeout S` 为每个候选的等价准备与求解设置共同的秒数预算。未验证候选保留 `NOT_RUN`，超时仍记为 `TIMEOUT`。
- 同一 track 的字节完全相同的网表可复用 STA。网表及功能模型都完全相同时可复用等价结果。查看 `sta_reused_from` 和 `formal_reused_from` 定位原始日志。活动标注功耗仍逐候选运行。
- `pareto.json` 中 `provisional_front` 供探索，可能含未证明的候选。正式 `front` 和推荐仍只接受 `PROVEN`。
