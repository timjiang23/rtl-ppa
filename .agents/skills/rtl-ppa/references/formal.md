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

## 等价验证用于 PPA

- 固定基线版本，使用相同的参数、输入、时钟和复位实例化 gold 和 candidate；给冲突的模块改名或沿用项目的独立读入脚本。复位和预热满足契约后，逐拍比较对应输出。对 ready/valid 接口检查握手和有效数据，包括背压等边界。
- 若优化改变流水级数，按已定义的固定延迟对齐 valid 和 payload，或按事务顺序建模。明确吞吐率和外部接口变化。对于初始化不定或含 don't-care 的比较，先确认等价定义与 X 语义。
- 使用 EQY 时，分别在 `[gold]` 和 `[gate]` 脚本中读入两版设计并对齐顶层。运行 `eqy -d build/equiv compare.eqy`，确认所有需证明分区的结果。RTL 对门级网表需要提供实际的单元功能模型，并检查未解析单元和黑盒。若沿用 `equiv_make` 流程，以 `equiv_status -assert` 检查剩余等价点。仅用 `equiv_induct` 时，还需单独建立初始同步条件。
- 在报告中附上属性、等价结论和边界，再比较两版 Yosys 面积与 OpenSTA 时序。

参考 [Yosys SAT 命令](https://yosyshq.readthedocs.io/projects/yosys/en/v0.57/cmd/index_formal.html) · [SymbiYosys Formal Verilog](https://yosyshq.readthedocs.io/projects/sby/en/latest/verilog.html) · [EQY 配置格式](https://yosyshq.readthedocs.io/projects/eqy/en/latest/config.html)。

## 综合后组合等价

`scripts/equivalence.py --top TOP --gold rtl.v --gate mapped.v --models cells.functional.v --out RUN`。重复 `--gold`、`--gate`、`--models` 提供多个文件。用综合同次导出的功能模型。RTL 对 RTL 时省略 `--models`。当前组合 SAT miter 可返回 PROVEN、FAIL、UNKNOWN、TIMEOUT 或 UNSUPPORTED。包含触发器、ICG、锁存器或无法展开的 Macro 时需要项目的时钟及复位证明；现有门级回归提供独立证据。

对单一正边沿、直接连到顶层时钟且具备同步高有效复位的设计，可加 `--cycles N --clock clk --reset rst`。第 1 步置复位，随后逐步比较，从任意二值初态启动。成功标为 BOUNDED_PASS。有界证据不进入默认正式推荐。

独立等价命令把经检查的 miter 写为 RTLIL，再让 SAT 直接加载它。准备命令和日志在 `prepare.ys`／`prepare.log`，求解命令和日志在 `equivalence.ys`／`equivalence.log`。单一 `--timeout` 覆盖两阶段。
