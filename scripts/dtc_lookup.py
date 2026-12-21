#!/usr/bin/env python
"""OBD-II DTC / PID lookup against the bundled OBDex-derived knowledge files.

Data: knowledge/reference/obd2-generic-dtc.json (9,533 generic codes, CC0-1.0,
source https://github.com/foerbsnavi/obdex — see knowledge/reference/SOURCE.md).

Usage:
  zcode-python -I scripts/dtc_lookup.py P0420 U0100          # exact lookups
  zcode-python -I scripts/dtc_lookup.py --search "fuel rail" # fuzzy search
  zcode-python -I scripts/dtc_lookup.py --family U0          # list one family
  zcode-python -I scripts/dtc_lookup.py --pid 0C             # OBD-II PID (mode 01)

Python API:
  from scripts.dtc_lookup import lookup, search, family, pid
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DTC_PATH = os.path.join(HERE, "..", "knowledge", "reference", "obd2-generic-dtc.json")
PID_PATH = os.path.join(HERE, "..", "knowledge", "reference", "obd2-pids.json")

CATEGORY = {"p": "powertrain", "c": "chassis", "b": "body", "n": "network", "?": "unknown"}

_dtc_cache: dict | None = None
_pid_cache: dict | None = None


def _dtc() -> dict:
    global _dtc_cache
    if _dtc_cache is None:
        with open(DTC_PATH, encoding="utf-8") as f:
            _dtc_cache = json.load(f)
    return _dtc_cache


def _pids() -> dict:
    global _pid_cache
    if _pid_cache is None:
        with open(PID_PATH, encoding="utf-8") as f:
            _pid_cache = json.load(f)
    return _pid_cache


def normalize(code: str) -> str:
    """Normalize user input to the DB key form: 'p0420' / 'p 0420' -> P0420."""
    return code.strip().upper().replace(" ", "").replace("-", "")


def lookup(code: str) -> dict | None:
    """Return {'category', 'title', 'common_causes': [...]} or None if unknown."""
    entry = _dtc().get(normalize(code))
    if entry is None:
        return None
    return {
        "code": normalize(code),
        "category": CATEGORY.get(entry["c"], entry["c"]),
        "title": entry["t"],
        "common_causes": entry.get("x", []),
    }


def family(prefix: str) -> dict:
    """All codes of one family, e.g. family('U0') -> {code: {...}}."""
    prefix = normalize(prefix)
    return {code: lookup(code) for code in _dtc() if code.startswith(prefix)}


def search(text: str, limit: int = 30) -> list[dict]:
    """Case-insensitive substring search over titles and common causes."""
    needle = text.lower()
    hits = []
    for code, entry in _dtc().items():
        if needle in entry["t"].lower() or any(needle in c.lower() for c in entry.get("x", [])):
            hits.append(lookup(code))
            if len(hits) >= limit:
                break
    return hits


def pid(hex_or_dec: str) -> dict | None:
    """OBD-II PID info: pid('0C') or pid('12') -> {'name', 'unit', 'formula'}."""
    key = hex_or_dec.strip().upper().replace(" ", "")
    if not key.startswith("0"):
        pass  # keys are two-hex-digit strings like '0C'
    for mode in ("mode01", "mode09"):
        entry = _pids().get(f"{mode}:{key.zfill(2)}")
        if entry is not None:
            return {"mode": mode, "pid": key.zfill(2), "name": entry["n"],
                    "unit": entry.get("u", ""), "formula": entry.get("f", "")}
    return None


def _format(entry: dict) -> str:
    lines = [f"{entry['code']}  [{entry['category']}]  {entry['title']}"]
    if entry["common_causes"]:
        lines.append("    common causes:")
        for c in entry["common_causes"][:6]:
            lines.append(f"      - {c}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if "--search" in argv:
        i = argv.index("--search")
        text = argv[i + 1]
        hits = search(text)
        print(f"search '{text}': {len(hits)} hits")
        for entry in hits:
            print(_format(entry))
            print()
        return 0
    if "--family" in argv:
        i = argv.index("--family")
        fam = family(argv[i + 1])
        print(f"family {argv[i + 1].upper()}: {len(fam)} codes")
        for code, entry in fam.items():
            print(f"  {code}  {entry['title']}")
        return 0
    if "--pid" in argv:
        i = argv.index("--pid")
        entry = pid(argv[i + 1])
        if entry is None:
            print(f"PID {argv[i + 1]}: not found (generic OBD-II PIDs only)")
            return 1
        print(f"PID {entry['pid']} ({entry['mode']}): {entry['name']}"
              f"  unit={entry['unit'] or '-'}  formula={entry['formula'] or '-'}")
        return 0
    missing = []
    for code in argv:
        entry = lookup(code)
        if entry is None:
            missing.append(normalize(code))
            continue
        print(_format(entry))
        print()
    if missing:
        print(f"not found in generic OBD-II table (may be manufacturer-specific): "
              f"{', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
