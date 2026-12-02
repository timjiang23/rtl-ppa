# Yosys 形式验证

## 选择检查方式

| 目标 | 执行 |
| --- | --- |
| 找安全属性反例，如 FIFO 越界、握手期间数据变化、算术截位错误 | 用 `formal --mode bmc --depth N` 检查前 N 个建模步 |
| 证明安全属性在任意时刻成立 | 用 `formal --mode prove --depth N` 尝试时序归纳，N 为最大归纳长度 |
| 验证有效事务、复位退出、FIFO 满/空或断言前提可达 | 用 SymbiYosys `mode cover` 运行对应的 `cover` |
| 验证小型、同周期接口的基线与优化 RTL | 用共享输入的 miter 和 `formal` |
| 处理复杂存储、多时钟、门级或大规模等价 | 使用项目已有 SymbiYosys、EQY 或经过验证的模型与策略 |

## 建模和运行

1. 定义 formal 顶层，将 DUT、时钟、复位与输入接入 harness。对单时钟同步逻辑，SAT 展开以同一时钟域的时序步推进寄存器。先确认所有被验证寄存器的时钟和边沿一致。使用 `always @(posedge clk)` 记录历史和有效位，在 `always @*` 中写不带消息的立即 `assert` 和 `assume`。本入口使用 Yosys 0.66 或更新版本做 SAT 检查。时钟触发断言、异步复位或多时钟应使用项目已验证的转换和任务。
2. 表达真正的接口约束，例如仅在首拍要求复位有效。约束外部协议，保留 DUT 输出供断言检查。用初始化或真实复位显式建立初始状态，使用 history-valid 或 reset-done 屏蔽尚未定义的比较。避免在 harness 中重写 DUT 的行为。
3. 用可达性覆盖确认存在合法轨迹，并覆盖每条关键断言的使能条件。检查 `assume` 是否相互矛盾、复位是否能退出、valid 是否能到达。对于关键属性，用刻意破坏的 DUT 或断言检验能否得到反例。
4. 运行 SAT，保留 `inputs.json`、`version.log`、`formal.ys`、`formal.log` 和可用的 `counterexample.vcd`。记录顶层、深度、初始状态和假设。BMC PASS 表示指定步数内无反例。归纳 PASS 表示在当前模型与假设下，基例和归纳步均通过。将归纳深度耗尽、超时和模型错误视为未得到结论。用日志区分基例反例和从任意状态开始的归纳步失败。

## 验证 RTL 优化

```bash
python3 "$skill_dir/scripts/equivalence.py" --top TOP --gold original.v --revised revised.v --out build/eq
```

- 组合等价可对定义的输入证明无反例，成功标为 `PROVEN`。重复 `--gold` 和 `--revised` 可以提供多个 RTL 文件。
- 同周期时序等价可加 `--cycles N --clock clk --reset rst`，适用于单一直接正边沿时钟与同步高有效复位。第 1 步置复位，逐周期比较，成功标为 `BOUNDED_PASS`。需要无界证明时，用专门的 RTL harness 建立初态、归纳不变量和接口假设，再尝试 `flow.py formal --mode prove`。
- 延迟对齐由 RTL harness 描述。共享输入，按确定的拍差延迟较早一侧的数据和 valid，再只对有效交易比较。遇到停顿和背压时，应按协议建模事务。用 `formal --mode bmc` 检查指定深度，或用 `--mode prove` 尝试时序归纳。即便延迟已对齐，有界通过也只覆盖给定深度。
- 综合候选只改变实现策略。技术映射正确性使用开发回归中的门级仿真检查，例如 Booth 穷举、FA/HA 极性和 ICG 使能行为。

等价脚本将已检查的 miter 写入 RTLIL。准备与求解分别记录在 `prepare.log` 和 `equivalence.log`；一个 `--timeout` 覆盖两阶段。
