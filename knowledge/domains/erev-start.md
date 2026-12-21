# 增程/混动车型：发动机起动链领域知识

状态：raw（来源：增程器行驶中自动起动失败案例，2026-12，XY-A 车型；信号名随车型变化，链条与量级可迁移）

## 预期事件序列模板（系统行为重建用，配合 helpers.first_deviation）

事件命名是车型语义，换车型/换版本必须重核对；窗口值来自**单次失败案例的实测锚点**，
只可作"对照起点"，不是正常值域（无成功样本，见文末待补资料清单）：

```yaml
name: erev-auto-start        # XY-A（Matrix_ECANFD_OIB v4.0.0），ch3
verified_by: 2026-12 失败案例实测（erev-start.md 各节锚点）
name_map:                    # 信号变化 -> 事件（helpers.signal_events 输入）
  - {signal: PDCU_engStartCmd_P,   old: 0, new: 1, event: start_cmd}
  - {signal: EMS_EngRunningSt_P,   old: 1, new: 2, event: cranking}
  - {signal: EMS_EngRunningSt_P,   old: 2, new: 3, event: running}
  - {signal: PDCU_engStopCmd_P,    old: 0, new: 1, event: stop_cmd}
  - {signal: EMS_EngRunningSt_P,   old: 3, new: 6, event: autostopping}
  - {signal: EMS_EngRunningSt_P,   old: 6, new: 1, event: back_ready}
expected:                    # 窗口为本次实测（失败案例），仅供对照定位
  - {name: start_cmd}
  - {name: cranking,   max_after_prev_s: 0.05}    # 实测 16ms；失败案例下界
  - {name: running,    max_after_prev_s: 3.0}     # 实测拖转 1.4s 后进入 RUNNING
  - {name: stop_cmd,   min_after_prev_s: 0}       # 本次 1.2s 后被叫停——是否正常待成功样本对照
  - {name: autostopping, max_after_prev_s: 0.05}  # 实测 12ms
```

用法与边界（见 automotive-fault-diagnosis §6a）：

- `expected` 中的窗口是**失败案例实测值**：cranking 16ms、autostopping 12ms 属指令响应时序
  （多案例一致后可收紧为"正常范围"）；running→stop_cmd 的 1.2s 无正常值域——无模板资格，
  只作对照展示。
- 同车型成功起动样本到位后：重算各 `min/max_after_prev_s`，并把失败案例的事件序列与之
  `first_deviation` 对照，才能区分"策略加载过早"与"硬件点不着"。
- 合成场景的完整闭环案例（正常 + 负载过早注入）在 `tests/cases/synthetic-erev-*.yaml`，
  用于回归验证重建机制本身。

## 起动链与各环节量级（实测参考值）

| 环节 | 信号锚点 | 实测量级（1.5L 增程器参考） |
| --- | --- | --- |
| 触发（自动） | PDCU_PowerMode 纯电→REV；SOC 低于阈值或功率需求高 | 本次 SOC≈23% 触发，121km/h 巡航 |
| 触发（用户） | BCM_EngineStartReq（0=Inactive/1=Local/2=Stop/3=Remote） | 自动起动时该信号保持 0 |
| 命令 | PDCU_engStartCmd（0/1）、fuelInjectInhibitCmd（1=喷油禁止） | 命令脉冲约 0.5s；喷油禁止常先于喷油使能 |
| 拖转 | PDCU_GCU_TorqueReq（+为电动拖转）、GCU_StCmd（4=TrqCtrl） | 需求爬升 +75Nm；高压电流抬升 ≈12kW（425V×28A） |
| 燃烧 | EMS_EngRunningSt（0=STANDBY/1=READY/2=CRANKING/3=RUNNING/6=AUTOSTOPPING） | 拖转峰值转速 ≈1470rpm，目标怠速 ≈1355rpm |
| 中止 | PDCU_engStopCmd、GCU 负扭矩主动制动 | 本次从起动命令到 STOP 仅 1.2s |
| 失败上报 | EMS_EngStartfailure、EMS_SystemErrorLevel（档位 2 = "Error But Affect Engine Start"） | 本次均为 0——短失败来不及置码 |

## 燃烧是否建立的三角验证

1. 喷油消耗（EMS_FuelConsump100ms）> 0 —— 注意这可能是喷油指令量，不等价于实际燃烧
2. 飞轮扭矩估计（EMS_EngFlywh）转正——本次燃烧短暂建立时约 +40~55Nm
3. 转速曲线形状——拖转峰值后单调衰减 = 无有效燃烧扭矩；成功起动应稳到目标怠速

## 策略时序审查要点（区分硬件 vs 策略）

- 发电负载（GCU_TorqueReq 负值）施加时刻 vs 喷油使能时刻：本次喷油使能后 ~130ms 负载即到 -39Nm，
  负载+摩擦（≈15Nm）≈ 燃烧扭矩上限（≈55Nm）→ 发动机必然失速
- 起动命令→STOP 的窗口时长：本次 1.2s；发动机仍在挣扎（飞轮扭矩 +44、负载已收回）时被叫停
- 失败后是否重试：本次 100 秒内未重试，SOC 持续下降——策略的放弃逻辑值得复现验证
- **判定"硬件点不着"还是"策略加载过早"，最直接的验证是取一次成功起动样本做同窗时序对比**

## 常见误区

- EMS 判 RUNNING ≠ 燃烧成功（状态机条件可能只是转速超阈值）
- 当前 DTC=0 且 Startfailure=0 ≠ 无故障（亚秒级失败来不及置码）
- GCU 实际扭矩/转速反馈常在 CAN FD 报文后半段（本车型 0x0F7 48 字节），经典 CAN 日志中不可读——
  判断"GCU 是否真出力"用高压电流抬升（≈拖转功率）替代

## 公开资料锚点（2026-12 检索，能解释什么/不能解释什么）

| 资料 | 能解释 | 不能解释（本案例缺口） |
| --- | --- | --- |
| [AUTOSAR CP SWS CAN NM（R23-11）](https://www.autosar.org/fileadmin/standards/R23-11/CP/AUTOSAR_CP_SWS_CANNetworkManagement.pdf)、[PRS NM Protocol（R22-11）](https://www.autosar.org/fileadmin/standards/R22-11/FO/AUTOSAR_PRS_NetworkManagementProtocol.pdf) | NM 报文机制、休眠/唤醒流程、"有序退网是规范行为"的判据 | 本车型 NM 报文（0x5B9）具体位定义与 OEM 参数（wait bus sleep time 等）——规范是机制，实现看车型 |
| [AUTOSAR PRS E2E Protocol（R24-11）](https://www.autosar.org/fileadmin/standards/R24-11/FO/AUTOSAR_FO_PRS_E2EProtocol.pdf)、[CP SWS E2E Library](https://www.autosar.org/fileadmin/standards/R26-11/CP/AUTOSAR_CP_SWS_E2ELibrary.pdf) | Checksum/AliveCounter 类信号（如 0x083 Checksum083）的用途：CRC 检内容损坏、counter 检丢失/重复 | 本车型 E2E 配置（profile/Data ID/CRC 算法）——验算失败时"配置不符"与"通信故障"并存 |
| [Understanding Automotive Electronics 6th ed.（公开 PDF）](https://schematicsforfree.com/files/Automotive%20&%20Transportation/Automotive/Other/Understanding%20Automotive%20Electronics%206th%20Ed.pdf)、[Toyota TCCS 培训手册](https://www.autonerdz.com/yabbfiles/Attachments/TCCS__TOYOTA_COMPUTER_CONTROLLED_SYSTEM_.pdf) | 拖转段转速波动是正常物理现象（压缩冲程阻力使转速在冲程间起伏；汽油机冷拖转典型 200-300rpm） | 本次 185→38rpm 骤降幅度超出常规波动的对应关系——需成功起动样本的同窗波形对照才能归类 |

**OEM 策略资料不可公开获得**（如实标注，不编造）：PDCU 起动编排策略（起动后多快允许加载发电负载、AUTOSTOPPING 的触发条件清单、失败放弃/重试逻辑）没有任何公开规范定义——AUTOSAR 只有机制层（如 EEM 概念），策略数值全部是 OEM 私有。

## [2026-12-21] 补强验收：E2E counter 单通道验算与 NM 观测（新结论）

- 来源：按 can-data-analysis §6.1（AUTOSAR E2E 判据）对同一份失败日志复检
- 教训与结论：
  - **0x083 在业务通道 ch3 上 RollingCounter083 连续（20605 帧记录序列零断点，平均周期 10.06ms 与标称吻合）**——在该记录序列中未发现可由该计数器识别的缺帧或重复（L1，可复算）。此前 85.7% "不连续"是跨通道重复记录混流的伪影。**据此不能断定"无内容改写"**（CRC 验算需已知正确的 E2E 配置，本车型配置未知），**也不能排除记录点之前/之后的丢失**；"通信丢帧导致起动失败"类假设在发送侧证据中被削弱而非排除，接收侧与内容完整性仍不可观测（数据局限）
  - 重复帧只出现在网关复制的其他通道（0x086 ch6 等），业务通道无重复——聚合判据要先按通道分流（vehicle-XY-A.md 已记录布局，此处补充 counter 验证维度）
  - NM 观测（0x5B9/0x584）：EMS `NMWakeupPower=3(ON)+GlobalWakeupFlag=1` 全程恒定（行驶中网络全程唤醒，无休眠转换场景）；OIB 同字段=0 与 EMS=3 并存——**NM WakeupPower 是节点视角字段，跨节点语义/同步差异需车型文档确认**，档位矛盾不直接判故障（L1 观测 + 待核实解释）
- 状态：counter 连续性为可复算的实测事实（verified，复算脚本在 e2e/audit_erev_check2.py）；NM 字段语义为待核实解释（raw）
- 关联：can-data-analysis §6.1；skills/automotive-fault-diagnosis §7 数据局限

## 待补资料清单（拿到即可把对应结论升级）

1. **同车型成功起动样本**（最高价值）：对照拖转波形、喷油使能时机、负载加载时机——直接区分"策略加载过早"与"硬件点不着"（任务书验收项；当前 res/ 仅一份失败日志，对照未做）
2. **OEM 增程器起动策略文档**（PDCU/EMS 策略标定）：AUTOSTOPPING 触发条件、负载加载时序的标定值
3. **CAN FD 完整日志**（48/32 字节报文全量记录）：GCU 实际扭矩/转速反馈、EMS_PDCU1 预测扭矩可读，"执行段"从物理侧量替代升级为直接观测
4. **诊断仪 DTC 快照/冻结帧**：本次亚秒级失败未置码，冻结帧可能记录到日志之外的传感器状态
5. **本车型 DBC/GDK 网络设计文档**：NM 报文位定义、E2E 配置参数、AUTOSTOPPING 信号语义
