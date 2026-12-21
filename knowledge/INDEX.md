# 知识库索引（knowledge/）

本目录存放按需读取的领域知识与车型档案，**不随技能自动加载**。分析任务开工前先查本索引；
写入新条目遵循 `skills/self-evolution` §4 的格式与闸门。

| 文件 | 主题 | 状态 |
| --- | --- | --- |
| [domains/erev-start.md](domains/erev-start.md) | 增程/混动车型发动机起动链：信号锚点、数值量级、燃烧验证 | raw |
| [domains/vehicle-XY-A.md](domains/vehicle-XY-A.md) | XY-A 车型（Matrix_ECANFD_OIB v4.0.0）：通道布局、截断清单、信号语义 | raw |
| [reference/SOURCE.md](reference/SOURCE.md) | 开源参考数据：通用 OBD-II DTC 码表（9,533 条）+ PID 表（132 条），OBDex/CC0 | external |

维护约定：

- 条目状态 `raw → verified` 需要 ≥2 个独立案例或外部验证（台架/诊断仪/固件日志）
- 车型档案只记"换一辆同款车依然成立"的事实；单次故障的结论放任务报告，不放这里
- `reference/` 条目来自外部开源数据集，不走 `raw → verified` 流程；更新方式是重新转换（见 SOURCE.md），并在报告引用时标注"通用码含义，非 OEM 官方文档"
