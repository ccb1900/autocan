#!/usr/bin/env bash
# ---
# name: autocan-setup
# author: ccb1900
# version: "1.0"
# description: AutoCAN environment setup. Installs CAN tooling (python-can, cantools) into ZCode's preinstalled Python.
# ---
# Idempotent: safe to run repeatedly. Already-satisfied requirements are skipped by pip.
# Never installs into a second virtualenv and never silently falls back to system Python.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REQUIREMENTS="$SCRIPT_DIR/../requirements-can.txt"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
ok()   { echo -e "  ${GREEN}✓${NC} $1"; }
fail() { echo -e "  ${RED}✗${NC} $1"; }
warn() { echo -e "  ${YELLOW}○${NC} $1"; }
info() { echo -e "  ${BLUE}→${NC} $1"; }

echo "============================================"
echo "  AutoCAN — Environment Setup"
echo "============================================"
echo ""

# ── 1. Locate ZCode's preinstalled Python (strict: no silent system-Python fallback) ──
echo "--- Python interpreter ---"
PY=""
if command -v zcode-python &>/dev/null; then
    PY="$(command -v zcode-python)"
    ok "zcode-python found at $PY"
else
    fail "zcode-python not found on PATH"
    if [ -n "${ZCODE_PREINSTALLED_TOOLS_AVAILABLE:-}" ]; then
        info "预装工具已启用但 zcode-python 不可用，请在 帮助 → 预装工具 中确认 Python 已就绪，重开终端后重试。"
    else
        info "请在 ZCode 桌面端通过 帮助 → 预装工具 启用 Python；或在 shell 配置文件中将 zcode-python 所在目录加入 PATH 后重试。"
        info "AutoCAN 拒绝静默使用系统 Python，以避免污染 ZCode 环境。"
    fi
    exit 1
fi
echo ""

# ── 2. Python version check ──
echo "--- Python version ---"
PY_VER="$("$PY" -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"
PY_MAJOR="$("$PY" -c 'import sys; print(sys.version_info[0])')"
PY_MINOR="$("$PY" -c 'import sys; print(sys.version_info[1])')"
if [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -ge 9 ]; then
    ok "Python $PY_VER (requires >= 3.9)"
else
    fail "Python $PY_VER is too old; AutoCAN requires Python >= 3.9 (zcode-python is expected to provide 3.10+)"
    exit 1
fi
echo ""

# ── 3. Install CAN tooling ──
echo "--- Install CAN dependencies ---"
if [ ! -f "$REQUIREMENTS" ]; then
    fail "requirements file not found: $REQUIREMENTS"
    exit 1
fi
if "$PY" -m pip install -r "$REQUIREMENTS"; then
    ok "pip install completed (already-satisfied packages were skipped)"
else
    fail "pip install failed — network or index issues are the most common cause"
    info "检查网络/代理后重试；也可手动执行: $PY -m pip install -r \"$REQUIREMENTS\""
    exit 1
fi
echo ""

# ── 4. Verify imports and version bounds ──
echo "--- Verify imports and versions ---"
if ! "$PY" - "$REQUIREMENTS" <<'PYEOF'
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
            failed = True
    except Exception as e:
        print(f"  \033[0;31m✗\033[0m {mod}: import failed ({e})")
        failed = True
sys.exit(1 if failed else 0)
PYEOF
then
    fail "Dependency verification failed. Run scripts/env_check.sh for details."
    exit 1
fi
echo ""

echo "============================================"
echo -e "  ${GREEN}AutoCAN setup complete.${NC}"
echo "  Run scripts/env_check.sh anytime to re-verify."
echo "============================================"
