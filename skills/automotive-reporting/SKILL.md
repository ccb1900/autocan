---
name: automotive-reporting
metadata:
  author: ccb1900
  version: "1.1"
description: "Organize CAN analysis results into deliverables. Use this skill after CAN analysis (decoding, anomaly detection, fault analysis) when the user wants results as files: an Excel data workbook (decoded signals, period statistics, anomaly evidence) and/or a Word fault-analysis report (objective, methods, findings with evidence, hypotheses with confidence, conclusions). Trigger on 生成报告, 输出Excel, 输出Word, 写报告, export report, 分析报告, 故障报告, 整理结果, or when a CAN analysis task completes and results need a shareable deliverable."
license: MIT
---

# 分析结果交付（automotive-reporting）

本技能定义 CAN 分析结果的交付规范。Excel/Word 文件一律使用 ZCode 内置插件：

- Excel → `spreadsheets:xlsx` 技能
- Word → `documents:docx` 技能

不要自行安装 openpyxl/python-docx 的替代实现，不要引入新的 Office 处理库。
分析数据先用 `can-data-analysis` 得到并校验，再进入本技能。

## 1. 交付物选择

| 用户要什么 | 交付 |
| --- | --- |
| 数据表、信号数据、统计表 | Excel（多 sheet 数据） |
| 故障分析报告、给同事/领导看的结论 | Word（结构化报告） |
| 两者都要（默认的完整交付） | Excel + Word，Word 引用 Excel 的 sheet 名 |

对话内先给"结论摘要"，再生成文件；文件生成后告知路径并复述关键结论。

## 2. Excel 数据表结构

Sheet 划分（按需裁剪，但 Overview 与 Anomalies 必须有）：

| Sheet | 内容 |
| --- | --- |
| Overview | 输入文件清单（路径、大小、帧数、时间范围）、DBC 版本、分析参数、结论摘要 |
| Messages | 每条报文统计：ID（十六进制）、报文名、发送 ECU、帧数、首末时间、周期 min/avg/p95/max（s）、异常标记 |
| Signals | 信号级统计：报文、信号、单位、min/avg/max、超范围次数、恒定标记 |
| Decoded | 解码后的信号时序数据（大文件时导出关键信号或异常段，注明抽样规则） |
| Anomalies | 异常事件表：类型（周期/丢帧/跳变/越界/冻结）、ID、信号、起始时间戳、时长、异常值、正常对照值、证据定位 |
| Unknown IDs | DBC 未定义 ID 及计数 |

格式要求：时间戳列保留 6 位小数；ID 用十六进制（0x 前缀）；每个 Sheet 首行为表头；Anomalies 是报告证据的来源，行号可被 Word 报告引用。

## 3. Word 故障分析报告结构

章节顺序固定（无内容的章节写"不适用"并说明原因，不要悄悄删掉）：

1. **分析目标与范围**：用户提出的问题、分析对象
2. **输入与版本**：日志文件（路径、大小、帧数、时间范围、采集起止）、DBC 文件及版本、软件版本（python-can/cantools 版本）
3. **数据完整性说明**：解码成功率、未知 ID 清单及占比、损坏帧数、日志中断段
4. **分析方法与参数**：使用了哪些统计/阈值（如周期异常阈值 1.5×p95）、窗口定义
5. **关键发现（观测事实与异常结果）**：逐条列出，每条带证据（ID/信号/时间戳/数值），引用 Excel Anomalies 行
6. **信号变化与时间窗口**：关键信号在窗口内的时间线摘要表
7. **诊断假设与置信度**：按 假设/支持证据/反证/替代解释/验证建议/置信度 结构（遵循 automotive-fault-diagnosis §5）
8. **反证与不确定性**：哪些证据不支持假设、哪些数据缺失、时基误差等
9. **后续验证建议**：可执行的操作清单
10. **结论**：≤200 字，结论分级用词（观测事实/异常结果/诊断假设/已确认根因）不得混用

## 4. 可追溯性规则

- 每个结论句必须能回溯：文件 → 报文 ID → 信号 → 时间戳 → 数值。
- 证据格式统一：`(文件名, 0x{id}, {signal}, t={ts}s, value={v}{unit})`。
- 禁止出现无证据的定量结论（"周期异常"必须带基线值与异常值）。
- 结论边界必须写明：基于 CAN 日志，未做独立验证的项要列出。

### 4.1 内容类型与证据要求

报告中的每类内容，证据要求不同，混用按不合格处理：

| 内容类型 | 报告中的位置 | 证据要求 |
| --- | --- | --- |
| 数据结论（观测事实/异常结果） | 第 5 章 | 本日志数据回溯（§4 证据格式），可复算 |
| **工程解释**（如"该退网行为符合网络管理休眠机制"） | 第 5/6 章 | 必须引出处：规范/供应商文档（可访问链接）或车型档案（knowledge/）；无出处时降级为"通用工程常识，待核实"，不得写成断言。**通用规范不能直接证明 OEM 具体实现**——规范只解释机制，车型行为需车型文档或日志内证据 |
| **诊断假设** | 第 7 章 | L1/L2 证据 + 反证 + 替代解释（fault-diagnosis §5）；通用码表/经验的输入要标注来源与"假设级" |
| **已验证结论** | 第 10 章 | 日志外独立验证记录（台架复现/诊断仪/固件日志），写明验证人与方式；无记录则禁用"已确认"用词 |

单次日志观察不能升级为通用规则；要沉淀通用规则走 self-evolution 的验证闸门，报告内保持案例级表述。

## 5. 置信度用词

| 用词 | 含义 |
| --- | --- |
| 观测事实 | 日志直接可见，无需置信度 |
| 异常结果 | 规则明确、可复算，说明所用阈值即可 |
| 假设（置信度高） | 多条独立证据一致，无反证，替代解释已被排除 |
| 假设（置信度中） | 证据一致但存在未排除的替代解释 |
| 假设（置信度低） | 证据单一或不完整，仅提示方向 |
| 已确认根因 | 必须有日志外独立验证，未验证前禁用 |

## 6. 生成前检查清单

- [ ] Overview 的输入信息与实际文件一致（帧数/时间范围来自本次分析，非估计）
- [ ] 所有异常都能在 Anomalies 表中找到对应行
- [ ] Word 各章节齐全，假设均有置信度与验证建议
- [ ] 无 L4 用词（"确认根因"等）除非有独立验证
- [ ] 工程解释均有出处（规范链接/车型档案）或已降级为"通用工程常识，待核实"（§4.1）
- [ ] 文件已成功打开校验（生成后重新读取检查，不要只看生成命令没报错）
