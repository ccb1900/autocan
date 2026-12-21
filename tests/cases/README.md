# cases/ — 真实案例回归测试（0.5.0）

每个 YAML 文件是一个**可复算的回归案例**：数据 + 工程师确认的事实 + 预期分析结果 + 禁止得出的结论。
运行器在 `tests/test_cases.py`，全量测试时自动执行。

## 字段说明

| 字段 | 含义 |
| --- | --- |
| `data` | 日志路径列表。合成案例相对 `tests/`；真实案例用 `${AUTOCAN_REAL_DATA}/...` 环境变量挂载，文件缺失时自动 skip（**真实数据永不进仓库**） |
| `dbc` / `dbc_encoding` | 数据库文件与编码（中文 DBC 常为 gbk） |
| `channel` | 业务通道（多通道日志只取一条，见 can-data-analysis §1/§3） |
| `signals` | 参与事件提取的信号清单 |
| `name_map` | 信号变化 → 命名事件（车型语义，来源见各案例 `verified_by`） |
| `expected` | 预期事件序列模板（`min/max_after_prev_s` 为相对前一事件的窗口）；无基线模板时为 null 并如实说明 |
| `expect.events_present` | 必须出现的事件名（存在性断言） |
| `expect.first_deviation` | `first_deviation()` 的预期结果（null=无偏离） |
| `forbid` | **禁止得出的结论**——报告与后续分析不得越界（防过度推断的机器化表达） |
| `verified_by` | 案例事实的来源（合成场景生成器 / 实测分析记录） |

## 添加新案例

1. 合成案例：先用 `tests/fixtures/gen_*.py` 造数据，再写 yaml（`verified_by` 指向生成器）。
2. 真实案例：数据放本地任意目录，`export AUTOCAN_REAL_DATA=<目录>`；`facts`/`expect` 只写有证据支撑的内容，写明 `verified_by`。
3. 每个案例的 `forbid` 至少一条——没有禁止结论的案例说明还没想清楚边界。
