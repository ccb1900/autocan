# 增程/混动车型：发动机起动链领域知识

状态：raw（来源：增程器行驶中自动起动失败案例，2026-12，XY-A 车型；信号名随车型变化，链条与量级可迁移）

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
