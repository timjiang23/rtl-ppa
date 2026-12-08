# rtl-orfs

在 Codex 中用 `$rtl-orfs` 做 SystemVerilog 严格 lint、ASIC RTL 综合、综合后时序与面积评估，以及基于 VCD/SAIF 的功耗估算和独立的功能等价检查。

## 使用

1. 在 Codex 中打开本仓库，或把完整的 [`.agents/skills/rtl-orfs/`](.agents/skills/rtl-orfs/) 复制到目标 RTL 仓库的 `.agents/skills/` 下，保留 `references/`。
2. 在目标项目中调用 `$rtl-orfs`，提供顶层、RTL 文件列表和时钟约束。优先用项目已有工具、库和入口；没有指定工艺时，新 ASAP7 基线用 **7.5T RVT TT**。
3. 默认只做到综合，不跑布局布线。使用 ORFS 时需要项目环境已配置 ORFS 及相应工具和工艺库，本仓库不打包这些依赖。

- [技能入口与运行命令](.agents/skills/rtl-orfs/SKILL.md)
- [可选：本地 DC 反馈校准](.agents/skills/rtl-orfs/references/dc-correlation.md)。每次回传先追加到项目私有反馈记录，下一轮选候选前先读记录，按流水级对照时序与面积并校准排序。只比较云端 ORFS 与本地 DC 目标库，不加跑 DC + ASAP7；交付以本地 DC 实测为准。工艺库和受限报告留在本地。

旧 `rtl-ppa` 流程及其基准保留在 [切换前的版本](https://github.com/timjiang23/rtl-ppa/tree/3e06b29bdfae00eba5072fe7e9744910e1076943)，不代表当前 `rtl-orfs` 的结果。
