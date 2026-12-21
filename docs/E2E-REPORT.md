# AutoCAN 0.1.0 端到端验收报告

**验收日期：** 2026-12-21
**验收环境：** macOS（Apple Silicon），ZCode 桌面版（zcode CLI 0.18.4），预装 Python（zcode-python，3.12.16）
**验收依据：** docs/SPEC.md §七
**数据说明：** 除仓库内合成 fixtures 外，任务一至任务四使用了**用户提供的真实车辆数据**（真实车型 DBC 与真实故障日志 BLF）。本报告中真实数据一律匿名化，原始文件未进入仓库。

## 1. 插件机制验收（SPEC §7A）

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| manifest 符合官方 schema | ✅ | `zcode plugins validate` 输出 "Plugin manifest is valid" |
| 插件被 ZCode 正确发现 | ✅ | 通过本地目录市场注册（`plugins marketplace add <dir>` → "Added marketplace dev-autocan-local (1 plugins)"） |
| 安装成功 | ✅ | `plugins install autocan@dev-autocan-local` → "Installed plugin autocan@dev-autocan-local (0.1.0) [enabled]" |
| Skills 正确加载 | ✅ | `plugins list` 显示 `skills: 3`；`skills list` 列出全部三个技能及其触发描述 |
| 安装脚本可重复运行 | ✅ | setup.sh 二次执行全部跳过已满足依赖并以校验通过结束 |
| 环境检查准确识别依赖状态 | ✅ | env_check.sh 就绪时输出各包实测版本与支持区间；未就绪时 exit 1 |
| 依赖安装失败路径清晰 | ✅ | 移除 zcode-python 后（受限 PATH）两脚本均 exit 1 并给出中文指引，无静默回退系统 Python |
| 不污染 ZCode Python 环境 | ✅ | 依赖直接安装进 zcode-python 的 pip 体系，无第二套 venv，无系统 Python 写入 |

## 2. CAN 文件解析验收（SPEC §7B）

`tests/fixtures/`（由 `gen_fixtures.py` 生成，369 帧，20 秒）覆盖全部要求场景。**26/26 测试通过**（`zcode-python -m unittest discover -s tests`）：

- ✅ 标准 CAN 帧（0x123/0x456/0x321）与扩展 CAN 帧（0x18FF10A5，29 位）
- ✅ Intel 与 Motorola 字节序（含同一报文内混合、手写大端负载的编解码一致性）
- ✅ 有符号信号（BatteryCurrent 负值解码正确）
- ✅ Multiplexed 信号（MuxSel 切换，mux 组互斥解码）
- ✅ 多条报文（5 个 ID）与不同时间戳（10ms/200ms/500ms/1s/2s 周期）
- ✅ 未知 CAN ID（0x7FF 不在 DBC，计数上报而非报错）
- ✅ 缺失/不匹配场景（EngineData 注入 0.7s 黑窗=丢 6 帧；截断帧 raise→allow_truncated 成功）
- ✅ 实际解析结果断言（解码物理值、间隔统计、异常定位），非仅"无异常抛出"

## 3. Agent 工作流验收（SPEC §7C，真实数据）

以下四个任务在真实 ZCode 会话中执行：Agent 加载已安装的 AutoCAN Skills，自主规划并编写 Python 分析代码，用 zcode-python 运行于用户真实数据。

### 任务一：基础解码 ✅

- 输入：真实整车 DBC（115 报文）+ 真实 BLF（2372737 帧 / 207.2s / 250 ID）
- 目标报文 0x83（EMS1_P，10ms 周期，13 信号，Motorola）解码成功率 100%
- 结果检查：物理值合理性核对（转速/状态机/rolling counter 翻转 0-15）、未知 ID 统计（146 个）、DLC 一致性核对

### 任务二：异常检测 ✅

- 按 DBC 反查 EMS 全部 15 条发送报文，流式统计周期
- 真实发现 1：多通道重复记录（0x83 原始 144235 帧 → 聚合后 20606 有效帧，p50=10.1ms 与 DBC 标称 10ms 吻合）——按 Skill §3 重复帧处理规则聚合后检测
- 真实发现 2：0x81（EMS_PDCU2_P）全程 12 处 15.8–19.0ms 周期抖动（基线 10ms、阈值 1.5×），每处输出异常帧对时间戳与前后正常对照

### 任务三：故障分析 ✅（现象：发动机无法启动）

- 现象结构化 → 状态机锚点定位窗口（EMS_EngRunningSt_P 全程仅 5 次转换）→ 启动指令链多信号时间关联：
  - t=101.261s PDCU_engStartCmd 0→1（SelfStartFlag=1，增程器自启动）
  - t=101.277s CRANKING；t=101.770s RUNNING（峰值 1473rpm）
  - t=102.461s **PDCU 主动下发 engStopCmd** → 12ms 后 AUTOSTOPPING → READY
- 供电排查：12V 拖转期间恒 13.7V 无跌落；动力电池 421–427V 正常；EMS 无失败标志、TotalFaultNum=0
- 结论分级（观测事实/异常结果/诊断假设）：启动执行链正常、停机为 PDCU 指令结果（置信度高）；PDCU 停机原因给出 3 个候选假设并附支持证据/反证/替代解释/验证建议；明确声明未做独立验证、不含 L4 结论
- 过程中发现并正确处理两个真实数据陷阱：DBC CAN FD 16 字节定义 vs 日志 8 字节（截断容忍解码）、GBK 编码 DBC 枚举乱码（不影响数值解码）

### 任务四：报告生成 ✅

- Excel（复用 ZCode 内置 spreadsheets:xlsx 技能 + 其设计系统）：5 个 Sheet（Overview / 启动链条时间线 / 报文周期统计 / 异常清单 / 信号统计），`xlsx.py validate` 通过（0 issues）
- Word（复用 ZCode 内置 documents:docx 技能）：R1 封面 + 目录（三段式页码）+ 十章结构，`postcheck.py` 通过（0 errors）；报告中的每个结论可回溯到 Excel 证据表与本报告时序（文件→报文 ID→信号→时间戳→数值）

## 4. 发布验收（SPEC §7D）

- ✅ README / README_CN 安装说明一致（本地市场 UI、CLI、dev-marketplace 布局三种方式）
- ✅ 版本号 0.1.0（manifest 与市场清单一致）
- ✅ 26/26 自动化测试通过
- ✅ 真实 ZCode 环境完成安装与端到端验收（本文档）
- ✅ 无隐式系统 Python、无重复安装 Office 依赖、无未声明依赖

## 5. 验收后的 Skill 迭代（真实数据反哺）

端到端过程中发现的真实陷阱已回写进 Skills，成为插件的领域知识资产：

1. **重复帧/多通道记录**（can-data-analysis §3、§6）：先按标称周期聚合再统计；median 基线失效场景与 DBC 标称周期优先原则
2. **DBC CAN FD 定义 vs 经典 CAN 记录**（can-data-analysis §5）：`allow_truncated` 两级解码策略与"信号不可读要如实声明"
3. **中文 DBC 的 GBK 编码**（can-data-analysis §5）：乱码识别与 `load_file(..., encoding="gbk")`
4. **指令因果方向确认 / 状态机锚点**（automotive-fault-diagnosis §4）：指令先于状态变化即归因指令侧；状态机枚举是最佳窗口锚点

## 6. 结论

AutoCAN 0.1.0 满足 SPEC 全部验收标准：插件机制、文件解析、四类 Agent 真实工作流、发布要求全部通过。用户安装后以自然语言提出分析需求，Agent 能够利用本插件的 Skills 与工具链自主完成解码、异常检测、故障分析与报告生成，全链路结论可追溯、结论分级严格。
