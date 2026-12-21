# knowledge/reference — 开源参考数据

本目录存放**外部开源数据集的精简副本**，供 Agent 在分析中直接查询（如 DTC 编号含义）。
与 `domains/` 的自积累知识不同，这里的条目来自公开数据源，更新走"重新转换"而不是 self-evolution。

## obd2-generic-dtc.json — 通用 OBD-II DTC 码表

| 项 | 值 |
| --- | --- |
| 来源 | https://github.com/foerbsnavi/obdex （data/generic/*_enriched.yaml） |
| 许可 | CC0 1.0（数据文件），见原仓库 LICENSE-DATA |
| 版本 | commit `9ba1ffa095f3140d9e21b985b322ddea3134bb60`（2026-12-21 转换） |
| 条目数 | 9,533（P0xx×3705、P2xxx×3495、U0xxx×1055、C0xxx×626、U3xxx×174、B0xxx×323、P3xxx×155） |
| 结构 | `{"P0001": {"c": "p", "t": "英文标题", "x": ["常见原因1", "…"]}}`；`c` 为类别首字母（p=powertrain, c=chassis, b=body, n=network） |
| 转换规则 | 仅保留英文 title 与 common_causes 英文标签；舍弃德文、长文描述、来源链接、likelihood；输出为无缩进 JSON |

适用范围与限制：

- **通用码（SAE J2012 风格 P0/C0/B0/U0 系列）语义为准**；厂商自定义码（P1/C1/B1/U1 系列、各 OEM 私有定义）不在本表中——国产车型的 DTC 多为厂商私有定义，查不到属预期，如实说明即可。
- 条目描述与常见原因是 OBDex 社区整理的工程经验，不是 OEM 官方文档；引用时注明"通用码含义"。

## obd2-pids.json — OBD-II PID 参数表（mode 01 / mode 09）

| 项 | 值 |
| --- | --- |
| 来源 | https://github.com/foerbsnavi/obdex （data/pids/mode01.yaml、mode09.yaml） |
| 许可 | CC0 1.0 |
| 条目数 | 132 |
| 结构 | `{"mode01:0C": {"n": "Engine RPM", "u": "rpm", "f": "(256*A+B)/4"}}` |

## 更新方法

```bash
git clone --depth 1 https://github.com/foerbsnavi/obdex.git /tmp/obdex
# 更新 SOURCE.md 中的 commit SHA 后，重跑转换（脚本逻辑见本文件"转换规则"）
```

## 查询工具

`scripts/dtc_lookup.py`：单码/批量/模糊搜索，亦可作为 Python 模块导入（`from scripts.dtc_lookup import lookup, search`）。
