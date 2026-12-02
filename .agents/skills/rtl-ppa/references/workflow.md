# RTL 与 PPA 工程参考

## 环境与库视图

- `toolchain` 在 Debian 13 x86-64 安装 Icarus Verilog 12.0、Yosys 0.66、配套 ABC 和 OpenSTA 3.2.0。在 GitHub 检出中从 `assets/toolchain/debian13-x86_64/` 读取固定的 Debian 包并校验 SHA-256，其余副本从 Debian 快照下载相同的包。OpenSTA 从内置资源校验并解包。Yosys 和 ABC 的 Debian 包均固定为 `0.66-1`。ABC 报告 1.01，源码提交为 `5d51a5e420f5de493d07bf61109a977248c86ffb`，构建日期为 2026-07-09。需要 `dpkg-deb` 和系统运行库，使用 Debian 下载时还需要 `curl`。安装目录可跨项目共用。Icarus 12.0 要求安装路径不含空格和 shell 特殊字符。已有旧工具链时，使用新的安装目录并加载其中的 `activate.sh`。其他平台的 Yosys 和 ABC 可参考 [OSS CAD Suite](https://yosyshq.readthedocs.io/projects/yosys/en/stable/getting_started/installation.html)。
- `synth` 和 `formal` 从 PATH 选择 Yosys，并校验版本至少为 0.66，实际版本写入 `version.log`。综合从该安装中选取同目录的 `yosys-abc`，要求其构建日期至少为 2026-07-09，并记录在 `abc-version.log`。用同一套 Yosys 和 ABC 做基线和候选版的 PPA 对比。
- `sta` 和 `power` 在 Debian 13 x86-64 默认使用内置 OpenSTA 3.2.0，其他平台从 PATH 查找 `sta` 或 `opensta`。两者均可通过 `--sta-bin` 指定 3.2.0 可执行文件，运行前校验确切版本并生成 `version.log`。项目自己的分析入口也使用 3.2.0。

- 记录 `iverilog -V`、`vvp -V`、`yosys -V`、`yosys-abc -q version` 和 `sta -version` 的输出。通过项目已有环境、容器或包管理器取得缺失工具。
- Liberty 提供时序弧、功耗模型和面积。Verilog 单元模型用于门级仿真。LEF 提供布局布线的抽象几何，SPICE/CDL 用于电路级流程。选用同一 PDK 发布的视图，核对 cell 和 pin 名称、供电端口与模型宏。显式例化或替换单元之前核对功能、极性和驱动强度。
- RTL 仿真与综合使用一致的功能参数。综合宏如 `SYNTHESIS` 可走不同代码路径，需额外验证。Icarus 与 Yosys 内建 SystemVerilog 前端各支持特定语言子集。遇到 package、interface 或复杂参数时核查工具报错及工程前端配置。

## 综合与时序

- `synth` 使用 `hierarchy -check`、`synth -flatten -noabc`、`dfflibmap`、`abc`、`check -assert`。确认映射覆盖锁存器、复位/置位极性及存储器，检查黑盒或未映射单元告警。宏的时序模型由项目在 STA 中另行提供。
- `--abc-delay-ps` 传给 ABC 的 `-D`，单位是 ps。SDC 周期使用 STA 命令单位。若用映射目标做扫点，记录 -D、时钟周期和约束文件，并用 OpenSTA 对成品网表重测。
- SDC 按工程接口建模时钟及派生时钟、输入输出的 min/max 延迟、时钟不确定度、驱动和负载。仅为已证明的路径添加时序例外。运行后检查时钟和约束覆盖、路径组、关键路径、worst slack、WNS/TNS、单位及告警；无路径或未约束时标记结果不可比较。
- 提供 `--spef` 时核对提取自同版网表、同角及名称映射，并用 OpenSTA 的寄生标注报告检查覆盖。没有 SPEF 时注明为无布线寄生的估算。布局前时序通常使用理想时钟，布线后的时钟模型跟随工程约束。

## 功耗与优化

- `--power` 使用工具默认活动，可用于标明假设的粗估。`--activity-vcd trace.vcd --scope tb/dut` 读取匹配综合网表层次的活动并输出标注覆盖。优先用有代表性的门级仿真工作负载。使用匹配的单元 Verilog 模型及供电宏，单元模型只在仿真环节加入。对无匹配、零活动或低覆盖先排查 scope、时间范围和层次，分别记录 internal、switching、leakage 及单位。
- 比较各版本时，对齐工艺角、电压、目标频率、约束、工具版本、寄生阶段及激励。根据需求试验流水级切分、算术位宽和符号、逻辑共享、扇出拆分等 RTL 改动。记录接口时延和吞吐率变化。对有顺序差异的优化使用按周期对齐的回归或等价性检查。
- 用 `stat -liberty` 的映射单元面积对比逻辑面积，用布局报告度量核心或芯片面积。每版保留 `inputs.json`、综合和 STA 日志、关键路径及测试结果。区分 RTL 仿真的功能活性、门级活动和布线后功耗估算。

## 官方文档

- [Icarus Verilog 编译选项](https://steveicarus.github.io/iverilog/usage/command_line_flags.html) · [vvp 运行选项](https://steveicarus.github.io/iverilog/usage/vvp_flags.html)
- [Yosys 技术映射命令](https://yosyshq.readthedocs.io/projects/yosys/en/stable/cmd/index_passes_techmap.html)
- [OpenSTA 命令](https://opensta.readthedocs.io/en/latest/Commands/) · [OpenSTA 示例](https://github.com/The-OpenROAD-Project/OpenSTA/blob/master/doc/Examples.md)

综合在粗粒度阶段输出 `memory.json` 和 `memory.rpt`。用 `--large-memory-bits N` 调整告警。报告记录逻辑容量、读写端口、时钟连线 ID、读延迟、碰撞 mask 和写使能分组。memory_map 之后的面积无法可靠归因时写为 N/A。未知 Macro 由 `mapping.json` 标出，探索报告将不完整的总面积标为空值。

加上 `--reject-large-memory` 可先运行粗粒度检查，在达到阈值时停止于 `memory_map` 之前。建议先看项目是否提供适用的 SRAM Macro。

每次综合、STA 和功耗生成 `liberty-audit.json`，记录原始和实际使用的 Liberty 哈希与可读出的单位。候选排名检查综合与 STA 的实际库序列、单位冲突、映射覆盖与有效的 setup／hold 约束。
