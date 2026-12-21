#!/usr/bin/env bash
# ---
# name: autocan-env-check
# author: ccb1900
# version: "1.0"
# description: AutoCAN environment check. Read-only verification of interpreter and CAN dependencies.
# ---
# Read-only: installs nothing. Exit 0 = environment ready; exit 1 = problems found.
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
ok()   { echo -e "  ${GREEN}✓${NC} $1"; }
fail() { echo -e "  ${RED}✗${NC} $1"; }
warn() { echo -e "  ${YELLOW}○${NC} $1"; }
info() { echo -e "  ${BLUE}→${NC} $1"; }

EXIT_CODE=0

echo "============================================"
echo "  AutoCAN — Environment Check"
echo "============================================"
echo ""

# ── 1. zcode-python present ──
echo "--- Interpreter ---"
if command -v zcode-python &>/dev/null; then
    PY="$(command -v zcode-python)"
    ok "zcode-python: $PY"
    "$PY" --version 2>/dev/null && ok "interpreter responds" || { fail "interpreter failed to run"; EXIT_CODE=1; }
else
    fail "zcode-python not found on PATH"
    info "请在 ZCode 桌面端 帮助 → 预装工具 中启用 Python 后重试。"
    echo ""
    echo "Result: NOT READY (see ✗ items above)"
    exit 1
fi
echo ""

# ── 2. CAN dependencies: imports, versions, supported ranges ──
echo "--- CAN dependencies ---"
if ! "$PY" - <<'PYEOF'
import re
import sys

def ver_tuple(s):
    t = tuple(int(p) for p in re.findall(r"\d+", s)[:3])
    return (t + (0, 0, 0))[:3]

# Bounds mirror requirements-can.txt. Update both together.
BOUNDS = {
    "can": (ver_tuple("4.3"), ver_tuple("5")),
    "cantools": (ver_tuple("39"), ver_tuple("47")),
    "asammdf": (ver_tuple("8"), ver_tuple("9")),
    "yaml": (ver_tuple("5.4"), ver_tuple("7")),  # PyYAML (import name: yaml)
}
failed = False
for mod, (lo, hi) in BOUNDS.items():
    try:
        m = __import__(mod)
        v = ver_tuple(getattr(m, "__version__", "0"))
        if lo <= v < hi:
            print(f"  \033[0;32m✓\033[0m {mod} {m.__version__} in [{lo[0]}.{lo[1]}, {hi[0]})")
        else:
            print(f"  \033[0;31m✗\033[0m {mod} {m.__version__} outside supported range [{lo[0]}.{lo[1]}, {hi[0]})")
            print("       → re-run scripts/setup.sh to install a supported version")
            failed = True
    except Exception as e:
        print(f"  \033[0;31m✗\033[0m {mod}: import failed ({e})")
        print("       → run scripts/setup.sh to install dependencies")
        failed = True
sys.exit(1 if failed else 0)
PYEOF
then
    EXIT_CODE=1
fi
echo ""

# ── 3. Optional packages used by reporting flows (provided by ZCode, never installed by AutoCAN) ──
echo "--- Reporting environment (provided by ZCode built-in plugins) ---"
"$PY" - <<'PYEOF' || true
for mod in ("openpyxl", "docx"):
    try:
        m = __import__(mod)
        print(f"  \033[0;32m✓\033[0m {mod} {getattr(m, '__version__', 'available')}")
    except Exception:
        print(f"  \033[1;33m○\033[0m {mod} not importable — Excel/Word skills handle their own setup when needed")
PYEOF
echo ""

if [ "$EXIT_CODE" -eq 0 ]; then
    echo "Result: READY — CAN analysis dependencies verified."
else
    echo "Result: NOT READY (see ✗ items above). Run scripts/setup.sh to fix."
fi
exit "$EXIT_CODE"
