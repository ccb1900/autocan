# AutoCAN

Automotive CAN bus data analysis for the ZCode Agent.

AutoCAN is a **ZCode plugin**. After installing it, you can ask the ZCode Agent in plain language to analyze CAN logs, decode signals with a DBC, locate anomalies, analyze faults, and generate Excel/Word reports — no need to learn python-can or cantools APIs, no standalone CAN software UI.

**AutoCAN is not a standalone CAN analysis tool.** The Agent plans and writes the analysis code; AutoCAN supplies the automotive domain skills, CAN tooling dependencies, and verified test fixtures.

## What you can ask

- "Decode signals of CAN ID 0x83 in this BLF file using this DBC."
- "Check whether the messages from this ECU have abnormal periods."
- "Analyze the CAN signals around the fault time and explain what happened."
- "Compare these two logs and list the differences."
- "Generate an Excel data table and a Word fault-analysis report from the results."

## Skills

| Skill | Purpose |
| --- | --- |
| `can-data-analysis` | Reading ASC/BLF/MF4 logs, loading/validating DBC, decoding signals (Intel/Motorola, signed/unsigned, multiplexed), period statistics, gap/missing-frame detection, signal spike/out-of-range/stuck analysis, multi-file comparison, data integrity checks |
| `automotive-fault-diagnosis` | Symptom structuring, fault time-window locating, ECU/message/signal selection, normal-vs-abnormal comparison, multi-signal correlation, hypothesis with evidence/counter-evidence/alternatives, strict conclusion grading (fact / anomaly / hypothesis / confirmed root cause) |
| `automotive-reporting` | Deliverables: Excel data workbook + Word fault-analysis report via ZCode's built-in spreadsheet/document plugins, with full traceability (file → message → signal → timestamp → value) |
| `self-evolution` | Self-improvement loop: distills durable pitfalls and domain knowledge discovered in real sessions back into the plugin (skills + `knowledge/` base), with dedup gates, runnable-verification requirements and a marketplace-sync step so improvements actually reach future sessions |

## Installation

### Option A — add this repository directly (verified)

The repository root ships a `marketplace.json` whose source is the plugin itself, so any clone of this repo is directly installable — no extra files needed:

1. Clone this repository (or download and unzip it).
2. In ZCode: **Plugin Marketplace → Add → Add Plugin Marketplace**, and paste the path of the **cloned repository folder**.
3. Install **AutoCAN** from the added marketplace and enable it.

CLI equivalent (ZCode desktop ships `zcode` via its app bundle):

```bash
git clone https://github.com/ccb1900/autocan.git
zcode plugins marketplace add <path-to-cloned-autocan>
zcode plugins install autocan@autocan
```

### Option B — dev marketplace layout (workspace-side)

Keep a workspace-level marketplace beside the plugin source (handy while developing):

```text
<parent-dir>/
  marketplace.json      # {"name":"dev-autocan-local","plugins":[{"name":"autocan","source":"./autocan", ...}]}
  autocan/              # this repository = the plugin root
```

CLI equivalent:

```bash
zcode plugins marketplace add <parent-dir>
zcode plugins install autocan@dev-autocan-local
```

### Option C — manual dependency setup (after installing through any channel)

```bash
# Install CAN tooling into ZCode's preinstalled Python (never system Python)
scripts/setup.sh
# Verify: interpreter, python-can/cantools/asammdf versions and supported ranges
scripts/env_check.sh
```

`setup.sh` is idempotent; it refuses to fall back silently to system Python and prints clear guidance when `zcode-python` is unavailable.

## Requirements

- ZCode desktop/CLI with the preinstalled Python (`zcode-python`) available.
- Python packages (installed by `scripts/setup.sh` into `zcode-python`):
  - `python-can>=4.3,<5` (verified with 4.7.0)
  - `cantools>=39,<47` (verified with 46.0.0 — note: cantools ≥ 45 uses the new Conversion API; the skills' examples only use APIs stable across 39–46)
  - `asammdf>=8,<9` (verified with 8.8.35; only needed for MDF4/MF4 measurements from CANape/INCA/CANoe)
- Excel/Word outputs are produced by ZCode's built-in spreadsheet/document plugins. AutoCAN installs no Office libraries.

## Running the tests

```bash
zcode-python -m unittest discover -s tests -p 'test_*.py' -v
# Real-data regression cases mount locally, never enter the repo:
export AUTOCAN_REAL_DATA=<dir with your recordings>
# Regenerate fixtures if needed:
zcode-python -I tests/fixtures/gen_fixtures.py        # base anomaly fixtures
zcode-python -I tests/fixtures/gen_startup_scenario.py  # synthetic EREV startup scenarios
```

44 tests + 3 regression cases cover: ASC/BLF reading consistency, standard + extended frames, Intel + Motorola byte order, signed signals, multiplexed messages, choices, truncated frames, unknown CAN IDs, period statistics, gap/missing-frame detection, out-of-range spikes, multi-bus (channel, ID) grouping with gateway replication, CAN-FD truncation detection, and injected anomalies (0.7 s blackout at t≈15 s; 600 V spike vs DBC max 500 V; 60→180→60 km/h).

## Repository layout

```text
autocan/
├── .zcode-plugin/plugin.json   # ZCode plugin manifest (validated by `zcode plugins validate`)
├── skills/                     # the four skills above
├── knowledge/                  # on-demand domain knowledge & per-vehicle dossiers (INDEX.md)
├── knowledge/reference/        # bundled open datasets (OBD-II DTC/PID tables, CC0) + provenance
├── scripts/setup.sh            # dependency installation (zcode-python only)
├── scripts/env_check.sh        # read-only environment check
├── scripts/sync_marketplace.sh # sync source → local dev marketplace (self-evolution §0)
├── tests/                      # unittest suite + fixtures + generator
├── tests/cases/                # reproducible regression cases (facts / expected / forbidden conclusions)
├── docs/SPEC.md                # project specification & acceptance criteria
├── docs/E2E-REPORT.md          # end-to-end acceptance report
└── README_CN.md                # 中文说明
```

## Scope

Analysis goes beyond single signals: system-behavior primitives (`state_transitions`, `signal_events`, `first_deviation`, `transition_durations` in `tests/helpers.py`) rebuild a target process (engine start, charging, thermal management) as a named event sequence and check it against a per-vehicle template distilled from verified cases (`knowledge/domains/`). Case YAMLs also carry `forbid` lists — machine-checked statements of which conclusions a case must NOT produce.

Built for log analysis only. AutoCAN does **not** send CAN frames, control vehicles, flash/calibrate ECUs, provide online diagnostics, or ship its own MCP server / UI / database. See `docs/SPEC.md` for the full scope contract and acceptance criteria.

## Bundled knowledge

`knowledge/reference/` ships open datasets (see `knowledge/reference/SOURCE.md` for provenance and licenses):

- **Generic OBD-II DTC table** — 9,533 codes with English titles and common causes, from [OBDex](https://github.com/foerbsnavi/obdex) (CC0-1.0). Communication-family codes (U-series) map directly to CAN troubleshooting.
- **OBD-II PID table** — 132 mode-01/09 parameters with units and formulas.

Query tool (also importable as a Python module):

```bash
zcode-python -I scripts/dtc_lookup.py U0100 P0420     # exact lookups
zcode-python -I scripts/dtc_lookup.py --search "fuel rail"
zcode-python -I scripts/dtc_lookup.py --family U0     # list one family
zcode-python -I scripts/dtc_lookup.py --pid 0C        # PID info
```

Manufacturer-specific codes (P1/C1/B1/U1 families) are not covered — that is expected; they require vehicle DTC documents. The fault-diagnosis skill wires this lookup into its DTC sweep step and enforces conclusion grading when using generic-code causes as hypotheses.

## License

MIT
