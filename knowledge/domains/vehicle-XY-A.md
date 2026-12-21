# 车型档案：XY-A（DBC：XY-A国内车_Matrix_ECANFD_OIB_v4.0.0）

状态：raw（来源：2026-12 实测分析；同款车/同版本 DBC 直接适用）

## 总线与通道布局（9 通道 BLF 实测）

- 业务总线：**ch3**（动力/整车主干：EMS/PDCU/GCU/BMS/BCM 关键报文都在此）
- 网关复制：0x083/0x081(部分)/0x1FB/0x1A6/0x300/0x3B1/0x584 等在 7 条通道各一份；
  0x086 在 ch3+ch6，0x398 在 ch3+ch1。**分析一律用 ch3**
- ch3 上 DBC 未覆盖的 ID 约 44% 帧数（诊断流、厂商私有），属正常
- DBC 为 GBK 编码：choices 枚举显示乱码时用 `load_file(path, encoding="gbk")`

## CAN FD 截断清单（经典 CAN 日志中不可读的信号）

| 报文 | DBC 长度 | 日志实长 | 不可读的关键信号 |
| --- | --- | --- | --- |
| 0x0F7 GCU1_P | 48B | 8B | **GCU_MotorSpd/MotorTqFb/DCHighVolt**（发电机实际转速/扭矩/母线电压） |
| 0x104 EMS_PDCU1_P | 32B | 8B | 预测扭矩、EngSpdAccel、AmbientPressure、RollingCounter/Checksum |
| 0x081 EMS_PDCU2_P | 16B | 8B | ShutdownTrigger、CamPosSensPulse、RollingCounter/Checksum |
| 0x103 PDCU_EMSCtrl_P | 16B | 8B | TransEngInputSpeed、EngPumpCmd、RollingCounter/Checksum |
| 0x636 EMS_CurrentDTC_P | 16B | 8B | FaultNum3~9（FaultNum1/2 可读） |

（dlc 字段为 CAN FD 长度码：0x081 显示 dlc=10 实际 8 字节，判断长度用 len(data)）

## 信号语义备注（实测解读）

- `PDCU_GCU_TorqueReq_P`：**正=电动拖转，负=发电负载**（起动编排与发电加载同用此信号）
- `EMS_ToltalFaultNum_P`（0x305）= 历史故障总数；当前故障看 0x636 的 TotalFaultNum/FaultNum1-2
- `EMS_EngFlywh_P`（0x086）：飞轮扭矩估计，燃烧建立时转正（+40~55Nm 量级），可作为点火成功判据
- 目标怠速 ≈1355rpm（EMS_TargetIdleEngSpd / PDCU_TargetIdleSpd 一致）
- `EMS_NMWakeupPower_P`（0x5B9）：节点视角电源档位 0=未置位/1=OFF/2=ACC/3=ON/4=START；
  注意 OIB（0x584）与 EMS 的档位可能不一致（实测 OIB=0、EMS=3=ON 并存）
- BMS_CurrentDTC 实测报 FaultNum1=306（含义待查 DTC 表）；EMS 历史 1 条故障

## 车辆运行参考值

- 121km/h 巡航：BMS 放电 ≈78-80A（425V），SOC 下降速率 ≈0.1%/5s（23%→19.4% / 207s）
- 冷却液 28.5°C = 常温停放后起动；油量 77.6-78.3%
- DCDC 正常工作时请求电压 13.65V、状态=conversion(3)
