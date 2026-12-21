# AutoCAN 项目建设说明（SPEC）

**项目仓库：** `ccb1900/autocan`
**项目名称：** AutoCAN
**目标平台：** ZCode Agent
**当前版本：** 0.1.0
**文档性质：** 本文档是 AutoCAN 的建设任务书与验收依据。先核验平台规范、后实现，一切以实测为准。

---

## 〇、规范核验结论（2026-12-21 实测）

按"先核验 ZCode 插件规范，再写 manifest"的要求，实施前完成了以下核验，**本文档后续内容已按实测结论修正**：

| 核验项 | 实测结论 | 依据 |
| --- | --- | --- |
| 插件 manifest | `.zcode-plugin/plugin.json`，字段：`name`、`version`、`description`、`description_i18n`、`author`、`license`、`skills`（指向目录） | 本机官方 spreadsheets 插件 0.2.10 源码 + plugin-creator 官方参考文档 |
| Skill 格式 | `skills/<name>/SKILL.md`，YAML frontmatter 必含 `name` 与 `description`，可选 `metadata` | 同上 |
| 本地安装机制 | 通过本地 dev marketplace：`<workspace>/plugins/marketplace.json` 列出插件，用户经 UI 添加市场并安装 | plugin-creator 官方技能 |
| zcode-python | 存在于 `/Users/ccb1900/.zcode/preinstalled-tools/production/bin/zcode-python`，Python 3.12.16，pip 网络可用 | 本机实测 |
| 依赖实测版本 | python-can 4.7.0（满足 `>=4.3,<5`）、cantools 46.0.0（超出任务书初猜的 `<42`，以实测为准） | pip dry-run + 实装验证 |
| Office 处理 | ZCode python 环境已预装 openpyxl 3.1.5、python-docx 1.2.0，Excel/Word 能力由内置插件承担，AutoCAN 不重复安装 | 本机实测 |
| CAN 数据验证 | 真实 DBC（115 条报文、BMS/EMS/OBC 等 ECU）与真实 BLF（237 万帧、250 个 ID、207 秒）均可被 python-can/cantools 正确解析 | 用户工作区真实数据实测 |
| CLI 校验 | `zcode` 命令不在 PATH；桌面版入口为 `/Applications/ZCode.app/Contents/Resources/glm/zcode.cjs` | 本机实测 |

---

## 一、产品定位

AutoCAN 是一个面向汽车 CAN 总线数据分析领域的 ZCode 插件。

用户安装 AutoCAN 后，可以直接向 ZCode Agent 提出类似需求：

- 分析这份 CAN 日志，找出异常报文。
- 根据 DBC 解码这份 BLF 文件。
- 分析某个 ECU 的通信周期是否异常。
- 检查某些信号是否存在丢帧、跳变或超限。
- 对比两次采集的 CAN 日志，找出差异。
- 根据故障发生时间，分析相关 CAN 信号的变化。
- 根据分析结果生成 Excel 数据表和 Word 故障分析报告。

Agent 负责理解任务、规划分析步骤、编写和执行 Python 分析代码、解释结果以及组织报告。

AutoCAN 提供汽车 CAN 领域知识、分析方法、专业 Python 依赖和必要的测试样本。

**AutoCAN 不是一个独立的汽车诊断平台，也不是一个需要用户学习新界面的 CAN 分析软件。**

## 二、核心架构原则

### 1. 复用 ZCode 的现有能力

必须优先复用 ZCode 已有能力，不重复建设。

| 能力 | 实现方式 |
| --- | --- |
| Agent 推理和任务规划 | ZCode Agent |
| Python 代码执行 | ZCode 预装 Python 环境（`zcode-python`） |
| CAN 日志解析 | python-can |
| DBC 解析与信号解码 | cantools |
| Excel 文件读写 | ZCode 内置 Excel 插件（spreadsheets:xlsx） |
| Word 文件读写 | ZCode 内置 Word 插件（documents:docx） |
| 领域知识和工作流 | AutoCAN Skills |
| 依赖安装和环境检查 | AutoCAN setup 脚本 |

AutoCAN 不应该：

- 自建 Python Runtime。
- 重复安装或实现 openpyxl、python-docx。
- 自研 CAN/DBC 解析器。
- 自研诊断推理引擎。
- 自建数据库、知识图谱或数据管理平台。
- 开发独立的 Web UI 或桌面 UI。
- 初期开发专用 MCP Server。

### 2. Agent 是分析执行者

不要把分析流程设计成固定的、僵化的命令集合。

正确模式：

1. 用户提出分析需求。
2. Agent 理解用户目标和输入文件。
3. Agent 读取相关 Skill。
4. Agent 制定分析计划。
5. Agent 编写 Python 代码调用专业库。
6. Agent 执行分析并检查结果。
7. Agent 根据证据形成结论。
8. 如有需要，调用 ZCode 内置 Excel/Word 插件生成交付物。

AutoCAN 的 Skills 教会 Agent 如何正确完成这些工作，而不是将所有分析逻辑封装成固定脚本。

## 三、技术依赖

### 第一版必须支持

| Python 包 | 用途 |
| --- | --- |
| python-can | CAN 消息读取、ASC/BLF 文件解析 |
| cantools | DBC 文件解析、CAN 信号解码 |
| asammdf | MDF4/MF4 测量文件解析（CANape/INCA/CANoe 导出，0.3.0 按需兑现引入） |

**实测确定**的依赖约束（在 ZCode Python 3.12.16 环境验证通过）：

```
python-can>=4.3,<5
cantools>=39,<47
asammdf>=8,<9
```

说明：任务书初稿猜测 `cantools>=39,<42`，实测环境中可安装且验证兼容的版本为 46.0.0，故按实测放宽上界；下界 39 保留以覆盖较老环境。版本约束以后续实测为准，不凭版本号假定兼容。

### 后续按需引入

| Python 包 | 引入条件 |
| --- | --- |
| pandas | 结构化数据分析环境缺失时 |
| scipy | 需要滤波、频谱或高级信号处理时 |
| plotly | 需要交互式图表时 |
| canmatrix | 其他 CAN 数据库格式转换时（0.3.0 起随 asammdf 附带可用） |

不为了看起来功能完整而一次性安装大量依赖。优先检测并复用 ZCode 已有 Python 包。

## 四、ZCode 插件实现要求

### 1. 插件结构（最终按 ZCode 插件规范确定）

```
autocan/                     # git 仓库根 = 插件根
├── .zcode-plugin/
│   └── plugin.json          # 插件 manifest（实测 schema）
├── README.md                # 英文安装使用说明
├── README_CN.md             # 中文安装使用说明
├── requirements-can.txt     # CAN 依赖约束
├── marketplace.json         # 便于将本仓库目录直接作为本地市场添加
├── docs/
│   └── SPEC.md              # 本文档
├── scripts/
│   ├── setup.sh             # 依赖安装
│   └── env_check.sh         # 环境检查
├── skills/
│   ├── can-data-analysis/SKILL.md
│   ├── automotive-fault-diagnosis/SKILL.md
│   └── automotive-reporting/SKILL.md
└── tests/
    ├── fixtures/            # ASC/BLF/DBC 测试样本 + 生成脚本
    ├── test_can_reading.py
    └── test_dbc_decoding.py
```

### 2. 插件清单

`.zcode-plugin/plugin.json` 按 ZCode 当前版本的官方 manifest schema 编写（已实测核对 spreadsheets 插件与 plugin-creator 参考文档），包含 `name`、`version`、`description`、`description_i18n`、`author`、`license`、`skills` 字段。

### 3. Python 环境

必须复用 ZCode 的 `zcode-python`。依赖安装通过：

```
zcode-python -m pip install -r requirements-can.txt
```

环境检查（`scripts/env_check.sh`）必须验证：

- `zcode-python` 是否存在。
- Python 版本是否满足依赖要求。
- `can` 模块是否可以导入。
- `cantools` 模块是否可以导入。
- 实际导入的包版本是否在支持范围内。

禁止：

- 静默切换到系统 Python。
- 自行创建第二套 Python 虚拟环境。
- 把依赖安装成功等同于插件完整可用。
- 不经检查就覆盖 ZCode 原有 Python 环境。

安装脚本有明确错误提示、可重复执行，并能正确处理安装失败。

## 五、Skills 设计

第一版提供三个 Skills。

### Skill 1：can-data-analysis

负责 CAN 数据读取、解码和基础分析，覆盖：

- ASC 文件读取；BLF 文件读取；DBC 文件加载。
- CAN ID 识别与过滤；标准帧和扩展帧。
- 信号解码；Intel / Motorola 字节序；有符号和无符号信号；Multiplexing。
- 时间戳处理。
- 报文周期统计；报文丢失和间隔异常检测。
- 信号缺失、跳变、越界分析。
- 多文件数据对比。
- 数据完整性和解析错误检查。

提供可执行的 Python 示例，并指导 Agent 对输入数据、解析结果和输出结果进行校验。

### Skill 2：automotive-fault-diagnosis

负责汽车故障分析方法，覆盖：

- 用户故障现象结构化。
- 故障发生时间和事件窗口定位。
- 相关 ECU 和 CAN 报文筛选；相关信号提取。
- 正常与异常工况对比；多信号时间关联分析。
- 异常模式识别；故障假设建立。
- 支持证据和反证分析；替代解释；后续验证建议。

必须严格区分：

1. **观测事实**：日志中实际记录的内容。
2. **异常结果**：统计或规则检测发现的问题。
3. **诊断假设**：根据证据提出的可能原因。
4. **已确认根因**：经过独立验证的故障原因。

不能把相关性直接解释为因果关系，不能仅凭 CAN 日志中的异常就声称已经确认硬件或软件根因。

### Skill 3：automotive-reporting

负责分析结果的组织和交付，报告必须覆盖：

- 分析目标和范围；输入文件和文件版本；DBC 文件及版本；分析时间范围。
- 数据完整性说明；分析方法和参数。
- 关键异常及证据；信号变化和时间窗口。
- 故障假设及置信程度；反证和不确定性；后续验证建议；分析结论。

Excel 和 Word 文件通过 ZCode 内置对应插件处理，不重复安装 Office 处理库。

报告能够追溯到原始文件、报文、信号和分析参数。

## 六、第一版功能范围

### 必须完成

1. ZCode 能正确识别并加载 AutoCAN 插件。
2. 三个 Skills 能被 Agent 正确发现和使用。
3. 自动检查并安装 CAN 相关依赖。
4. 能读取 ASC 文件。
5. 能读取 BLF 文件。
6. 能读取 DBC 文件。
7. 能正确解码 CAN 信号。
8. 能进行基础报文和信号分析。
9. 能进行基本异常检测。
10. 能围绕故障时间窗口开展分析。
11. 能生成结构化分析结果。
12. 能调用现有 Excel 插件生成分析数据表。
13. 能调用现有 Word 插件生成故障分析报告。

### 暂不建设

- 主动发送 CAN 报文；车辆控制；ECU 刷写；ECU 标定；在线车辆诊断。
- 自研 CAN 协议解析引擎；自研故障诊断专家系统。
- 数据库管理平台；云端数据管理平台。
- 专用 MCP Server；独立可视化工作台。

如后续有明确需求，再通过独立版本规划引入。

## 七、测试和验收标准

不能只以目录完整、文件存在、依赖安装成功作为验收标准。必须进行真实端到端测试。

### A. 插件机制验收

- 插件能够被 ZCode 正确发现。
- manifest 符合官方 schema。
- Skills 能够正确加载。
- 安装脚本可以重复运行。
- 环境检查能够准确识别依赖状态。
- 依赖安装失败时能够给出清晰错误。
- 不污染或替换 ZCode 原有 Python 环境。

### B. CAN 文件解析验收

`tests/fixtures/` 准备最小可复现测试样本（`gen_fixtures.py` 可重复生成）：

- ASC 文件；BLF 文件；DBC 文件。

覆盖：

- 标准 CAN 帧；扩展 CAN 帧。
- 不同字节序（Intel / Motorola）。
- 有符号信号；Multiplexed 信号。
- 多条报文；不同时间戳（不同周期）。
- 未知 CAN ID（DBC 中不存在）。
- 缺失或不匹配的 DBC 信号（周期丢失段）。

验收时必须检查实际解析结果，而不是只检查程序没有抛异常。

### C. Agent 工作流验收

**任务一：基础解码** — 提供 ASC/BLF 和 DBC，解码指定 CAN ID 的信号。验收：Agent 能够自主完成读取、解码、结果检查和输出。

**任务二：异常检测** — 检查某 ECU 的报文周期是否异常。验收：Agent 能够统计周期、识别异常间隔、提供对应报文和时间证据。

**任务三：故障分析** — 提供故障现象和日志，分析故障发生前后的 CAN 信号变化。验收：Agent 能够建立事件窗口、提取相关信号、形成诊断假设，并明确结论边界。

**任务四：报告生成** — 将分析结果整理成 Excel 和 Word 报告。验收：Agent 能够复用 ZCode 内置 Excel/Word 插件完成文件生成，报告中的关键结论可追溯到分析证据。

### D. 发布验收

- README 中有清晰的安装说明；中文和英文文档一致。
- 插件版本号正确；所有测试通过。
- 至少在一个真实 ZCode 环境中完成安装和端到端验收。
- 没有依赖未声明、隐式系统 Python、重复安装 Office 依赖等问题。

## 八、实施顺序

1. ✅ 检查 ZCode 当前插件规范和 Python 环境规范。
2. ✅ 对照官方 Excel 插件验证安装与 Skill 机制。
3. 创建 `ccb1900/autocan` 仓库。
4. 建立插件结构和 manifest。
5. 编写三个 Skills。
6. 实现依赖安装和环境检查脚本。
7. 准备 CAN/DBC 测试样本。
8. 编写解析与解码测试。
9. 在真实 ZCode 环境中完成端到端验收。
10. 修复问题并发布 `0.1.0`。

不为了追求架构完整而增加无必要的服务、抽象层或独立运行时。

## 九、官方参考资料

- ZCode 主仓库：https://github.com/zai-org/ZCode
- python-can：https://python-can.readthedocs.io/
- cantools：https://cantools.readthedocs.io/
- 本机官方插件源码（spreadsheets 0.2.10、documents、plugin-creator 0.1.1）作为 manifest/skill/setup 的第一手依据。

## 十、交付要求

1. GitHub 仓库 `ccb1900/autocan`。
2. 完整可安装的 ZCode 插件。
3. 三个可用 Skills。
4. 依赖安装和环境检查脚本。
5. CAN/DBC 测试样本。
6. 自动化测试。
7. 中英文 README。
8. 安装和使用说明。
9. 真实 ZCode 环境端到端测试报告。
10. `0.1.0` 发布版本。

**最重要的验收原则：用户安装 AutoCAN 后，不需要理解 python-can、cantools 的 API，也不需要手动编写分析程序。用户只需描述分析目标，ZCode Agent 就能利用 AutoCAN 的领域知识和 Python 工具完成任务。**
