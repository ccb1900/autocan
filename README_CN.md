# AutoCAN（汽车 CAN 总线数据分析）

面向 ZCode Agent 的汽车 CAN 总线数据分析插件。

安装 AutoCAN 后，直接用自然语言让 ZCode Agent 分析 CAN 日志、按 DBC 解码信号、定位异常、分析故障并生成 Excel/Word 报告——不需要学习 python-can/cantools 的 API，也不需要独立的 CAN 分析软件界面。

**AutoCAN 不是一个独立的 CAN 分析软件。**Agent 负责理解需求、规划并编写分析代码；AutoCAN 提供汽车领域知识（Skills）、CAN 工具链依赖和经过验证的测试样本。

## 你可以直接这样提问

- "用这份 DBC 解码这个 BLF 文件里 0x83 报文的信号。"
- "检查这个 ECU 的报文周期是否异常。"
- "分析故障发生时间前后的 CAN 信号变化，解释发生了什么。"
- "对比这两份日志，找出差异。"
- "把分析结果整理成 Excel 数据表和 Word 故障分析报告。"

## Skills 一览

| Skill | 职责 |
| --- | --- |
| `can-data-analysis` | ASC/BLF 日志读取、DBC 加载校验、信号解码（Intel/Motorola、有符号/无符号、多路复用）、报文周期统计、丢帧/间隔异常检测、信号跳变/越界/冻结分析、多文件对比、数据完整性检查 |
| `automotive-fault-diagnosis` | 故障现象结构化、故障时间窗定位、ECU/报文/信号筛选、正常与异常工况对比、多信号时间关联、假设-证据-反证分析；结论严格分级（观测事实 / 异常结果 / 诊断假设 / 已确认根因） |
| `automotive-reporting` | 结果交付：Excel 数据工作簿 + Word 故障分析报告（通过 ZCode 内置表格/文档插件生成），全链路可追溯（文件 → 报文 → 信号 → 时间戳 → 数值） |

## 安装

### 方式 A —— 直接添加本仓库（已实测）

仓库根自带 `marketplace.json`（source 即插件本身），克隆本仓库后无需任何额外文件即可安装：

1. 克隆本仓库（或下载解压）。
2. 在 ZCode 中打开 **插件市场 → 添加 → 添加插件市场**，粘贴**克隆出的仓库目录**路径。
3. 在添加的市场中安装并启用 **AutoCAN**。

CLI 等价操作（ZCode 桌面版自带 zcode CLI）：

```bash
git clone https://github.com/ccb1900/autocan.git
zcode plugins marketplace add <克隆的autocan目录>
zcode plugins install autocan@autocan
```

### 方式 B —— dev marketplace 布局（开发态）

在插件源码旁维护工作区级市场，便于边开发边安装：

```text
<父目录>/
  marketplace.json      # {"name":"dev-autocan-local","plugins":[{"name":"autocan","source":"./autocan", ...}]}
  autocan/              # 本仓库 = 插件根目录
```

CLI 等价操作：

```bash
zcode plugins marketplace add <父目录>
zcode plugins install autocan@dev-autocan-local
```

### 方式 C —— 安装后手动配置依赖

```bash
# 把 CAN 依赖装入 ZCode 预装 Python（绝不使用系统 Python）
scripts/setup.sh
# 校验：解释器、python-can/cantools/asammdf 版本与支持范围
scripts/env_check.sh
```

`setup.sh` 可重复执行；当 `zcode-python` 不可用时拒绝静默回退到系统 Python，并给出明确的处理指引。

## 环境要求

- ZCode 桌面版/CLI，预装 Python（`zcode-python`）可用。
- Python 依赖（由 `scripts/setup.sh` 安装到 `zcode-python`）：
  - `python-can>=4.3,<5`（实测 4.7.0）
  - `cantools>=39,<47`（实测 46.0.0；注意 cantools ≥ 45 启用新 Conversion API，本插件 Skills 示例只使用 39–46 均稳定的 API）
  - `asammdf>=8,<9`（实测 8.8.35；仅 MDF4/MF4 测量文件（CANape/INCA/CANoe 导出）需要）
- Excel/Word 输出由 ZCode 内置表格/文档插件完成，AutoCAN 不安装任何 Office 处理库。

## 运行测试

```bash
zcode-python -m unittest discover -s tests -p 'test_*.py' -v
# 真实数据回归案例本地挂载（真实数据永不进仓库）：
export AUTOCAN_REAL_DATA=<存放日志的本地目录>
# 需要时重新生成样本：
zcode-python -I tests/fixtures/gen_fixtures.py          # 基础异常样本
zcode-python -I tests/fixtures/gen_startup_scenario.py  # 合成 EREV 起动场景
```

44 个测试 + 3 个回归案例覆盖：ASC/BLF 读取一致性、标准帧 + 扩展帧、Intel + Motorola 字节序、有符号信号、多路复用报文、choices 枚举、截断帧、未知 CAN ID、周期统计、丢帧/间隔检测、越界跳变，以及三处注入异常（t≈15s 处 0.7s 黑窗；600V 越界 vs DBC 上限 500V；60→180→60 km/h 跳变）。

## 仓库结构

```text
autocan/
├── .zcode-plugin/plugin.json   # ZCode 插件 manifest（已通过 `zcode plugins validate`）
├── skills/                     # 上述三个 Skills
├── knowledge/reference/        # 内置开源数据集（OBD-II DTC/PID 码表，CC0）+ 来源说明
├── scripts/setup.sh            # 依赖安装（仅使用 zcode-python）
├── scripts/env_check.sh        # 只读环境检查
├── tests/                      # unittest 测试 + 样本 + 生成脚本
├── docs/SPEC.md                # 项目建设说明与验收标准
├── docs/E2E-REPORT.md          # 端到端验收报告
└── README.md                   # 英文说明
```

## 范围边界

仅面向日志分析。AutoCAN **不会**发送 CAN 报文、控制车辆、刷写/标定 ECU、提供在线诊断，也不内置 MCP Server / 独立界面 / 数据库。完整范围契约与验收标准见 `docs/SPEC.md`。

## 内置知识库

`knowledge/reference/` 内置开源数据集（来源与许可见 `knowledge/reference/SOURCE.md`）：

- **通用 OBD-II DTC 码表** — 9,533 条码及英文标题、常见原因，来自 [OBDex](https://github.com/foerbsnavi/obdex)（CC0-1.0）。U 系列通信类码与 CAN 排障直接对应。
- **OBD-II PID 参数表** — 132 条 mode-01/09 参数（含单位与换算公式）。

查询工具（亦可作为 Python 模块导入）：

```bash
zcode-python -I scripts/dtc_lookup.py U0100 P0420     # 精确查询
zcode-python -I scripts/dtc_lookup.py --search "fuel rail"
zcode-python -I scripts/dtc_lookup.py --family U0     # 列出某族
zcode-python -I scripts/dtc_lookup.py --pid 0C        # PID 信息
```

厂商自定义码（P1/C1/B1/U1 族）不在表中——属预期，需要车型 DTC 文档解读。故障诊断技能已把码表查询接入 DTC 快扫步骤，并用通用码常见原因作候选假设时强制按结论分级约束。

## 许可证

MIT
