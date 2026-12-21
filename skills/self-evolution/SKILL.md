---
name: self-evolution
metadata:
  author: ccb1900
  version: "1.0"
description: "Self-evolution loop for AutoCAN: distill durable lessons, pitfalls and domain knowledge discovered in real analysis sessions back into the plugin, so future sessions get smarter (越用越聪明). Invoke after completing a substantive CAN analysis task, when the user says 复盘, 进化, 自进化, 沉淀教训, 总结经验, 越用越聪明, lessons learned, retrospective, evolve skill, or when you notice you made an avoidable mistake worth encoding. Not for transient task status or one-off conclusions."
license: MIT
---

# 自进化（self-evolution）

把真实分析会话中发现的可复用教训沉淀回插件本体，让下一次会话更聪明。
本技能定义：什么值得沉淀、沉淀到哪里、如何去重、如何验证、如何生效。

## 0. 生效链（最高优先级规则）

插件改动的最后一环是让它到达"生效层"，缺任何一步都等于没进化：

```
源码仓（skills/ + knowledge/ + scripts/ + tests/）
  → 测试通过（zcode-python -m unittest discover -s tests -v）
  → git commit + push
  → 同步 marketplace（bash scripts/sync_marketplace.sh）
  → 提醒用户：更新/重装插件刷新 cache，下次会话才生效
```

历史教训（实测 2026-12）：源码已进化并提交，但 marketplace/cache 未同步，导致后续会话仍加载旧版技能，把已记录的坑重新踩了一遍。**同步 marketplace 之前，进化没有发生。**

## 1. 入口闸门（防知识腐化）

每条候选教训必须**同时满足**四条，否则不沉淀：

- [ ] **可复用**：对未来会话有直接行为影响（会改变做法 / 避免踩坑），而非本次任务的过程记录
- [ ] **耐久**：不依附单辆车的偶发状态。"某车 SOC 23%" 不值钱，"增程器自动起动的信号链"才值钱
- [ ] **可验证**：能给出可运行的判据/代码/数值范围；不能验证的要标注"待验证经验"及验证方法
- [ ] **非重复**：先 `grep` 现有 SKILL.md 与 `knowledge/`；已覆盖的只做措辞精化，不新增条目

宁可漏存，不可滥存。任务结论、临时状态、一次性数值不进插件。

## 2. 分诊：沉淀到哪里？

| 教训类型 | 去处 | 判据 |
| --- | --- | --- |
| 通用方法论 / 高频坑（任何车型任何日志都适用） | 对应 SKILL.md 正文 | 出现 ≥2 次，或一旦踩中代价高（浪费一轮分析） |
| 领域知识（架构 / 信号链 / 数值参考） | `knowledge/domains/<topic>.md` | 跟随车型或架构，不适合写成通用规则 |
| 车型档案（信号语义、已知缺口、通道布局、DTC 表） | `knowledge/domains/vehicle-<车型>.md` | 绑定具体车型 / DBC 版本 |
| 可运行的判据 / 修复 | `tests/helpers.py` + fixture + 测试 | **能写成代码的必须写成代码**，文档只留一句指针 |
| 环境基建（依赖 / 脚本） | `scripts/` 或 docs/SPEC.md | 与分析方法无关 |

**SKILL.md 有大小预算**：技能正文随每次会话加载进上下文，目标 ≤ ~250 行/技能；每次新增前先问能否合并或删旧。装不下的进 `knowledge/`（按需读取，不自动加载）。

## 3. 挖掘清单（会话里找什么）

1. **错误与修正**：API 误用、被吞的异常、看错单位/时基、被推翻的错误假设。每条按"错误做法 → 正确做法 → 为什么"写
2. **领域发现**：新架构（增程/混动/新平台）、信号链语义、状态机含义、典型数值（正常范围、起动链各环节量级）
3. **数据形态**：新日志形态（多通道、CAN FD 截断、编码异常、采集器怪癖）
4. **流程改进**：更快的定位路径、新的验证手段、步骤顺序调整
5. **外部输入**：用户纠正（重点！）、口头约定、DTC 对照表、车型配置信息

## 4. 写入规范

### knowledge/ 条目格式

```markdown
## [YYYY-MM-DD] <一句话标题>
- 来源：<案例文件/场景，一句话>
- 教训：<发现的内容，含信号名/数值/证据指针>
- 状态：raw（单一案例，待更多佐证）| verified（≥2 案例，或经台架/诊断仪独立验证）
- 关联：<SKILL.md 章节 / 其它条目>
```

### SKILL.md 增补格式

- 与既有风格一致（表格 / 要点），措辞克制，一条教训只落一处
- 实测得出的教训标注场景与年份（如"实测案例 2026-12"），方便日后核对是否过时
- 改了哪个 SKILL.md，就 bump 其 `metadata.version`

## 5. 验证与生效（不可跳过）

1. 涉及代码判据的：补 helpers / fixture / 测试，全套 `zcode-python -m unittest discover -s tests -v` 通过后再提交
2. `git add -A && git commit && git push`
3. `bash scripts/sync_marketplace.sh`，确认输出 "marketplace synced"
4. 向用户说明：cache 需更新/重装插件，新知识在下一次会话生效

## 6. 反模式

- 把本次任务的结论/状态抄进 SKILL.md（那是任务产物，不是方法）
- 同一主题多条散落（堆叠不去重）
- 只改源码不同步 marketplace（见 §0）
- SKILL.md 无限膨胀——技能页保持精炼，知识库按需读
- 只沉淀"成功经验"，不沉淀"错误教训"——错误教训价值更高，优先级反而应该更高
