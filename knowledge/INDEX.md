# 知识库索引（knowledge/）

本目录存放按需读取的领域知识与车型档案，**不随技能自动加载**。分析任务开工前先查本索引；
写入新条目遵循 `skills/self-evolution` §4 的格式与闸门。

| 文件 | 主题 | 状态 |
| --- | --- | --- |
| [domains/erev-start.md](domains/erev-start.md) | 增程/混动车型发动机起动链：信号锚点、数值量级、燃烧验证 | raw |
| [domains/vehicle-XY-A.md](domains/vehicle-XY-A.md) | XY-A 车型（Matrix_ECANFD_OIB v4.0.0）：通道布局、截断清单、信号语义 | raw |

维护约定：

- 条目状态 `raw → verified` 需要 ≥2 个独立案例或外部验证（台架/诊断仪/固件日志）
- 车型档案只记"换一辆同款车依然成立"的事实；单次故障的结论放任务报告，不放这里
