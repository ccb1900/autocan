---
name: can-data-analysis
metadata:
  author: ccb1900
  version: "1.4"
description: "Automotive CAN bus data analysis. Use this skill any time the input or output involves CAN bus logs or DBC files: read and parse .blf / .asc logs, load and validate .dbc databases, decode CAN signals (Intel/Motorola byte order, signed/unsigned, multiplexed), filter by CAN ID, standard/extended frames, analyze message periods, missing frames and abnormal gaps, detect signal dropouts/stuck values/out-of-range spikes, compare two logs, and check data integrity. Trigger when the user mentions CAN, CAN报文, 报文, DBC, BLF, ASC, 解码, 信号, ECU通信, 周期, 丢帧, 总线日志, 车辆日志分析, or asks to decode/analyze vehicle network recordings."
license: MIT
---

# CAN 数据分析（can-data-analysis）

本技能让 Agent 使用 python-can（读日志）+ cantools（读 DBC/解码）完成 CAN 总线数据分析。
你（Agent）负责理解需求、规划步骤、编写并运行 Python 代码、校验结果、给出带证据的结论。
不要把分析交给臆测——每一步都运行代码、检查中间结果。

## 0. 环境前置

1. 先运行插件根目录的 `scripts/env_check.sh` 确认环境；若失败，运行 `scripts/setup.sh` 安装依赖后重试。
2. 始终用 `zcode-python` 运行分析代码，禁止静默切换系统 Python。
3. 首次接触一批数据时，先做 §1 的概览，再进入具体分析。
4. 遇到特定车型/架构时，先查插件 `knowledge/INDEX.md` 是否已有该车型档案与领域条目（通道布局、截断清单、信号语义），避免重复踩坑。

## 1. 核心概念速查

| 概念 | 要点 |
| --- | --- |
| CAN ID | 11 位标准帧（`is_extended_id=False`）或 29 位扩展帧（`True`）。同一总线上两者可共存，比较 ID 时注意区分 |
| DLC / data | 数据长度 0-8（经典 CAN）或更大（CAN FD）。日志帧的 dlc 可能与 DBC `length` 不一致，需检查。注意 BLF 的 dlc 字段可能是 CAN FD 长度码（实测见过 dlc=10 而 `len(data)=8`）——判断字节长度一律用 `len(msg.data)`，不要用 dlc |
| 通道（channel） | 一个 BLF 可同时记录多条总线（python-can 的 `msg.channel`）。同一报文常被网关复制到多条总线：各通道帧数几乎相同、同一 ID 总量成倍膨胀。所有按 ID 的统计/周期/存活/时间线分析都要按 `(channel, ID)` 分组并只取一条业务通道 |
| Intel（little-endian） | 信号低位字节在前；cantools 中 `byte_order="little_endian"` |
| Motorola（big-endian） | 高位字节在前；cantools 中 `byte_order="big_endian"`。同一报文可混有两种字节序 |
| 物理值转换 | `physical = raw * scale + offset`；cantools `decode_message(..., scaling=True)` 默认完成。带符号信号由 DBC 的 `is_signed` 决定 |
| choices | DBC 中 `choices={0:"Off",1:"On"}` 的枚举信号；`decode_choices=True` 时返回文本，统计数值时要传 `False` |
| multiplexing | 一条报文内由 `switch` 信号选择有效信号组。`decode_message` 自动按 mux 值解出对应组；分析时要按 mux 值分桶 |
| 未知 CAN ID | 日志中存在但 DBC 未定义的 ID。**这不是错误**，是信息：记录下来（可能是诊断 ID、厂商私有或 DBC 版本不符） |
| 时间戳 | ASC/BLF 记录的是采集时刻序列。BLF 经 python-can 读出为绝对 Unix 时间戳；ASC 通常为相对记录开始的秒值。跨文件比较前先确认时基 |

## 2. 总工作流

1. **明确任务**：输入文件路径、目标 ID/信号/ECU、时间范围、期望输出。
2. **概览（必做）**：文件类型、帧总数、时间范围、ID 列表与占比；多通道日志按 `(channel, ID)` 统计并核对各通道帧数；对 DBC `length` > 8 的报文核对日志实际 `len(data)`（截断征兆，见 §5）。
3. **加载 DBC 并校验**：报文数量、目标 ID 是否有定义、信号清单。
4. **解码**：逐帧解码目标 ID，处理未知 ID 与解码失败。
5. **分析**：按需求做周期/丢帧/信号/对比分析。
6. **校验输出**：结论与原始帧对得上（能指出 ID、时间戳、数值）。
7. **汇报**：事实与推断分开；给出证据表。
8. **输出卫生**：信号清单与 choices 枚举可能上百行（实测一条信号带 1023 个枚举值），打印前截断；大结果落盘成文件再分段查看，避免撑爆输出。

## 3. 读取日志（python-can）

```python
import can

# ASC
messages = can.ASCReader("log.asc")
# BLF（大文件流式读取，不要 list() 全部载入）
messages = can.BLFReader("log.blf")

total = 0
t_first = t_last = None
for msg in messages:          # msg.arbitration_id, msg.is_extended_id, msg.dlc, msg.data, msg.timestamp, msg.channel
    total += 1
    if t_first is None:
        t_first = msg.timestamp
    t_last = msg.timestamp
print(total, t_first, t_last)
```

要点：

- 大文件（百万帧级）用流式循环，边读边聚合，避免一次性载入内存。
- `msg.timestamp` 为浮点秒；做周期分析时不要四舍五入过粗（保留至少 6 位小数）。
- `can.MessageSync(messages, period=...)` 可用于对齐重放，分析原始周期时不需要。
- 读完记录 `total`：解析器静默跳过的损坏行不会出现在循环里；用文件大小/行数交叉核对数量级。
- **重复帧（真实日志常见）**：同一 ID 在同一标称周期内被记录多次（多通道记录、网关转发）。若某 ID 帧数远超 `时长/标称周期`，先按周期窗口聚合到"有效发送序列"再做周期统计，否则中位数/基线会被重复帧污染（实测案例：10ms 报文被记录 7 遍，median gap≈0）。
- **多通道日志（先于重复帧处理）**：先看各通道帧数与各自 ID 集合；同一 ID 出现在 N 条通道且计数接近 = 网关复制（正常现象，不是数据错误）。随后的时间线、周期、存活检查都限定在单条业务通道上做（用 `helpers.group_by_channel_id`），混合多通道会污染周期基线与 gap 统计。

### 3.1 MDF4/MF4（CANape、INCA、CANoe 导出，用 asammdf）

`python-can` 不读 MDF4；用 `asammdf`（已在 requirements-can.txt 中）。识别标准是 **Vector CAN bus logging 约定**：通道组 `acq_name` 为 `CAN<n>`，成员通道为 `CAN<n>.CAN_DataFrame.ID / .DataBytes / .IDEXT / .Dir` 等。

```python
import re
import numpy as np
from asammdf import MDF

mdf = MDF("measurement.mf4")
can_bus_re = re.compile(r"(?i:CAN)(\d+)")

for group in mdf.groups:
    acq = group.channel_group.acq_name or ""
    if not can_bus_re.fullmatch(acq):
        continue                       # 跳过普通测量信号通道组
    prefix = f"{acq}.CAN_DataFrame"
    sel = mdf.select([f"{prefix}.ID", f"{prefix}.DataBytes"])
    ids = sel[0].samples               # u32 报文 ID
    data = sel[1].samples              # 每帧字节数组（bytearray / uint8 数组）
    master = group.master_channel_name
    ts = mdf.get(master, raw=True).timestamps   # master 时间轴
```

要点：

- 一份 MF4 可能同时含多条总线（`CAN1`/`CAN2`…）与普通测量通道（温度/电流采样），先按 `acq_name` 分清，CAN 帧流分析与 ASC/BLF 相同（转成 `can.Message` 后走 §3 流程；`helpers.load_frames("x.mf4")` 已实现该转换）。
- 带 DBC 信号解码：`mdf.get_can_signal("CAN1.报文名.信号名", database="matrix.dbc")` 直接返回物理值序列，适合快速抽信号；批量全量解码仍建议转 `can.Message` 走 cantools 统一路径。
- CANoe 导出时常把 DBC 以附件形式嵌入 MF4；`canmatrix.load_can_database` 与附件 md5 缓存可复用嵌入库，但优先用用户提供的外部 DBC 并核对版本。
- `.dat`（CANape 老格式）走 `MDF(..., version=...)` 同一路径；若文件不是 CAN bus logging 结构（纯测量 MF4），报错信息要说清"该文件无 CAN_DataFrame 通道组"，不要臆造帧数据。

## 4. 加载 DBC（cantools）

```python
import cantools

db = cantools.database.load_file("matrix.dbc")   # 自动识别 .dbc
print(f"messages={len(db.messages)} nodes={[n.name for n in db.nodes]}")

m = db.get_message_by_frame_id(0x123)            # 扩展帧 ID 直接用 29 位整数
print(m.name, m.senders, m.length, m.is_extended_frame, m.cycle_time)
for s in m.signals:
    print(s.name, s.start, s.length, s.byte_order, s.is_signed, s.scale, s.offset, s.unit, s.choices)
```

要点：

- 先校验再使用：目标 ID 在 DBC 中是否存在；DLC 是否与日志一致；DBC 是否含扩展帧（与日志匹配）。
- `db.messages` 支持 `m.frame_id`、`m.name`、`m.senders`（发送 ECU）、`m.cycle_time`（DBC 标称周期 ms，是周期分析的基线）。
- 反查某 ECU 的发送报文：`[msg for msg in db.messages if msg.senders and msg.senders[0] == "EMS"]`。
- DBC 加载报错时先怀疑文件编码/语法，再怀疑版本；不要自行修改用户的 DBC。

## 5. 解码信号

```python
import can
import cantools
from collections import defaultdict

db = cantools.database.load_file("matrix.dbc")

frames = defaultdict(list)        # frame_id -> [(timestamp, decoded_dict_or_None, raw_bytes)]
unknown_ids = defaultdict(int)    # DBC 未定义的 ID -> 计数
decode_fail = defaultdict(int)    # 有定义但解码失败的 ID -> 计数

for msg in can.BLFReader("log.blf"):
    fid = msg.arbitration_id
    if db.get_message_by_frame_id(fid) is None:
        unknown_ids[fid] += 1
        continue
    try:
        decoded = db.decode_message(fid, msg.data, decode_choices=False)  # 数值分析用 False
        frames[fid].append((msg.timestamp, decoded, bytes(msg.data)))
    except Exception:
        decode_fail[fid] += 1
```

要点：

- `get_message_by_frame_id` 对不存在的 ID 会抛 `KeyError`——用 try/except 或先构建 `known_ids = {m.frame_id for m in db.messages}`。
- 需要区分"信号没解码"与"信号恒为默认值"：打印原始字节。典型失效策略值：`0xFF` 填充（= 255/511/-1）、全 0。
- 扩展帧 ID 不要做掩码截断；python-can 与 cantools 都使用完整 29 位 ID。
- 解码失败的常见原因：DLC 短于 DBC `length`（截断帧）。可用 `db.decode_message(fid, data, allow_truncated=True)` 容忍并单独统计。
- **DBC CAN FD 定义 vs 经典 CAN 记录（实测高频坑）**：DBC 中定义为 16/24/32/64 字节的 CAN FD 报文，日志可能只记录了经典 8 字节帧，逐帧解码全部抛 `DecodeError: Wrong data size`。此时对信号做"截断容忍重试"：先普通解码，失败再用 `allow_truncated=True`，并统计两类的数量；若目标信号位于 8 字节之后，它在该日志中**不可读**——如实报告，不要用默认值冒充。
- **截断在概览阶段就能发现**：按 ID 统计 `len(msg.data) < DBC length` 的帧数（`helpers.detect_truncation`）。`allow_truncated=True` 会**静默跳过**放不进数据的信号——非 mux 报文的某个信号永远不出现在 decode 结果里，就是截断的直接征兆。因截断不可读的关键信号要在报告的"数据局限"中列明。
- **解码失败率 100% ≠ 数据问题**：某 ID 全部帧解码失败且 `len(data)` 正常时，先打印第一个异常的完整 traceback 再下结论。实测高频坑：把 cantools 的 `Message` 对象当 `Database` 用（`msg.decode_message(data)`），正确写法是 `db.decode_message(fid, data)`；这类 AttributeError 被 `except Exception` 吞掉后，表象与"数据损坏"一模一样。
- 日志打印 ID 一律用 `f"0x{fid:X}"`：计数字典的 key 是 int，直接打印会把 0x92 显示成 146，造成误读。
- **DBC 编码（中文 DBC 常见）**：枚举 choices/注释出现乱码（如 `½ûÖ¹Æð¶¯`）时，DBC 是 GBK/GB2312 编码被按 UTF-8 读取。数值解码不受影响；需要正确显示中文时，用 `cantools.database.load_file(path, encoding="gbk")` 重载，或对照信号语义解读。
- 计算解码成功率并报告：`成功数 / (成功数 + 失败数)`；截断容忍成功的帧单独标注。

## 6. 报文周期统计与丢帧检测

```python
import statistics

def period_stats(timestamps):
    """timestamps: 同一 ID 按时间排序的时间戳列表 -> 统计间隔。"""
    gaps = [b - a for a, b in zip(timestamps, timestamps[1:])]
    if not gaps:
        return None
    qs = sorted(gaps)
    return {
        "n": len(timestamps),
        "min": min(gaps),
        "avg": statistics.mean(gaps),
        "p95": qs[int(len(qs) * 0.95) - 1],
        "max": max(gaps),
    }
```

异常间隔检测（DBC `cycle_time` 缺失时用 p95 作基线）：

```python
base = m.cycle_time / 1000 if m.cycle_time else stats["p95"]
alerts = [(t_prev, t_curr, gap) for (t_prev, _), (t_curr, _) in zip(pairs, pairs[1:])
          if (gap := t_curr - t_prev) > base * 1.5]   # 阈值按任务定，报告时要写明
```

要点：

- 基线选择有先后：**DBC `cycle_time` 优先**；仅当 DBC 未给周期时才用数据 median/p95。日志存在重复帧时 median gap 会失真（见 §3），必须先聚合到有效发送序列。
- 聚合后用实测 p50 与 DBC 标称周期互相印证：两者吻合说明聚合正确、DBC 周期有效；偏差明显要在报告中说明（DBC 过时或报文实际周期与标称不同）。
- 用**中位数/p95** 作正常周期基线更稳健（个别大间隔不影响）。
- 检测"丢失 N 帧模式"：`gap ≈ N × base` 说明丢了 N-1 帧；`gap >> base` 且后接恢复正常 → 瞬时丢帧/节点复位/休眠。
- 区分两种"消失"：单 ID 消失（节点问题）vs 一批 ID 同时消失（总线/记录仪/休眠问题）。
- 证据必须包含：ID、异常间隔起点与终点时间戳、间隔时长、前后的正常周期对照。

### 6.1 通信现象的工程解释与观测边界

"报文消失/异常"在报告里要区分到机制级，三种解释有各自的观测判据：

| 现象 | 工程解释 | 日志中的区分判据（行为特征，非状态断言） |
| --- | --- | --- |
| 有序退网（休眠流程） | 网络管理协调的休眠：节点先停止 NM 发送、进入 Prepare Bus-Sleep，随后停发业务报文 | NM 报文发送/控制位变化与该节点业务报文停止呈**先后顺序**，随后出现网络静默期；恢复时 NM 报文先于业务报文再现 |
| 节点消失（掉电/复位/掉线） | 无可观测的退网过程 | 该节点全部 ID（含 NM 报文）**同时**停发；复位场景恢复时 NM 报文先出现且常伴随版本/计数字段变化。此特征是**指向**，不是证明 |
| 瞬时丢帧 | 总线干扰/缓冲溢出，节点仍在线 | 前后帧周期正常，仅单 ID 缺失；rolling counter（若有）跳变缺号 |

**NM 观测边界**：AUTOSAR CAN NM 的节点内部状态机（Repeat Message / Ready Sleep / Pre-Sleep / Bus-Sleep）**不在 NM PDU 中直接暴露**——NM PDU 可观测的只有发送行为、控制位向量（如 Active Wakeup Bit）与网络信息位。因此：没有 OEM 网络设计资料时，只能判定"日志行为符合某类网络管理流程"，**不能断言节点进入了哪个具体 NM 状态**；反之，未观察到 NM 告别动作也不能唯一证明掉电/复位——报告统一用"特征指向 + 观测边界"表述。

来源与适用范围：退网机制与 NM 报文行为见 AUTOSAR CP SWS CAN Network Management（Bus-Sleep/Prepare Bus-Sleep、`CANNM_WAIT_BUS_SLEEP_TIME`，https://www.autosar.org/fileadmin/standards/R23-11/CP/AUTOSAR_CP_SWS_CANNetworkManagement.pdf）；NM PDU 字段定义见 AUTOSAR PRS Network Management Protocol（https://www.autosar.org/fileadmin/standards/R22-11/FO/AUTOSAR_PRS_NetworkManagementProtocol.pdf）。**规范定义的是机制，具体车型的 NM 报文 ID/信号位以该车型 DBC 与网络设计文档为准。**

观测边界（写进报告的数据局限）：

- 多数记录仪默认**不记录错误帧**：日志里没有 error frame ≠ 物理层无错误；`msg.is_error_frame` 有值才可用，无值时"总线干扰"类假设要写明不可观测。
- **E2E 保护是内容层机制，不是丢帧机制**：日志中的 `*Checksum`/`*AliveCounter` 类信号（如 0x83 的 Checksum083/RollingCounter083）是 AUTOSAR E2E 保护的载体——CRC 检测**内容损坏/网关改写/伪装**，counter 检测**丢失/重复/延迟**（AUTOSAR PRS E2E Protocol，https://www.autosar.org/fileadmin/standards/R24-11/FO/AUTOSAR_FO_PRS_E2EProtocol.pdf）。counter 跳变才是丢帧判据；仅验算 CRC 失败指向内容问题。验算需限定单条业务通道的有效序列（多通道重复帧会污染 counter 连续性，见 §3）。
- **counter 连续的证明边界**：counter 连续仅说明**该记录序列中未检出**缺号/重复——不能单独证明报文内容完整性（内容完整性需 CRC 验算，且前提是已知正确的 E2E 配置），也不能排除记录点之前/之后的丢失。两类结论不可混写。
- E2E 参数（CRC 算法/Data ID/counter 位宽）是 OEM 配置：验算不通过时，"配置与假设不符"与"通信故障"两种解释并存，不能直接判故障。

## 7. 信号级异常检测

- **跳变（spike）**：相邻样本差分超过信号合理变化率，或滑动窗口内极差超阈值。报告跳变前后各一个正常值。
- **越界**：DBC `minimum/maximum` 是电气/协议范围，超出即异常；再叠加任务给定的工程合理范围（如转速 < 0 或 > 8000）。
- **冻结（stuck）**：应随工况变化的信号长时间恒定（如车速非 0 段内车速信号值不变）。注意与"正常恒定"区分（怠速时转速低波动是正常）。
- **失效默认值**：信号跳变为 0xFF/511/255/-1 等填充值并保持，通常是节点进入失效策略，不是真实物理值。这是通用工程惯例而非单一规范要求：判据是"跳变并保持 + 与物理工况矛盾"（0xFF 也可能是真实满量程值），有 DBC invalid/initial 值定义或 OEM 文档时以它们为准。
- 每类异常都要输出：信号名、异常值、发生时间戳、持续时间、正常对照值。

## 8. 多路复用报文

```python
# mux 报文：decode 返回的 dict 只含当前 mux 组的信号
decoded = db.decode_message(0x321, data, decode_choices=False)
mux_val = decoded["MuxSel"]          # switch 信号本身总在结果中
# 按组分桶后再分别统计，不要把不同 mux 组的同名时序混在一起
```

## 9. 多文件对比

1. 各文件分别跑 §2 概览（帧数、时间范围、ID 集合）。
2. 对比 ID 集合：新增/消失的 ID 往往对应功能或配置差异。
3. 对共同 ID 对比：周期统计（p95/max）、信号分布（min/avg/max）、异常清单。
4. 报告差异表：ID/信号、文件 A 值、文件 B 值、差异说明。两文件时基不同时先各自相对化（t - t_first）。

## 10. 校验清单（输出前必查）

- [ ] 帧总数、时间范围与概览一致；文件没有读到一半静默中断。
- [ ] 解码成功率、未知 ID 列表、解码失败计数都已报告。
- [ ] 多通道日志已按 (channel, ID) 区分；周期/存活/时间线限定单条业务通道。
- [ ] 解码失败率 100% 的 ID 已打印第一个异常 traceback，排除了 API 误用。
- [ ] DBC length > 8 的报文已核对实际 payload 长度；截断导致不可读的关键信号已列入数据局限。
- [ ] 周期异常有"正常基线 + 异常帧时间戳"证据；信号异常有"正常对照值"。
- [ ] 结论中所有数值都能追溯到具体文件、ID、信号、时间戳。
- [ ] 时基/单位一致（ms vs s、物理值 vs 原始值）。

> 分析结束后若发现可复用的教训/领域知识（新坑、新数据形态、新车型语义），调用 `self-evolution` 技能沉淀回插件。
