#!/usr/bin/env bash
# Sync plugin source to the local dev marketplace so installed-plugin
# refreshes pick up changes. Missing this step leaves the cache stale:
# future sessions keep loading the old skills (see skills/self-evolution §0).
#
# Usage: bash scripts/sync_marketplace.sh
# Override the destination with AUTOCAN_MARKETPLACE=/path/to/marketplace/autocan
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
DST="${AUTOCAN_MARKETPLACE:-$HOME/.zcode/cli/plugins/marketplaces/dev-autocan-local/autocan}"

if [ ! -d "$SRC/skills" ]; then
  echo "error: run this script from within the autocan plugin checkout" >&2
  exit 1
fi

mkdir -p "$DST"
rsync -a --delete \
  --exclude '.git' --exclude '.gitignore' \
  --exclude 'README.md' --exclude 'README_CN.md' --exclude 'LICENSE' \
  --exclude '__pycache__' \
  "$SRC"/ "$DST"/

if diff -rq \
  --exclude '.git' --exclude '.gitignore' \
  --exclude 'README.md' --exclude 'README_CN.md' --exclude 'LICENSE' \
  --exclude '__pycache__' \
  "$SRC"/ "$DST"/ > /dev/null; then
  echo "marketplace synced: $DST"
  echo "note: refresh/reinstall the plugin in ZCode to update the loaded cache."
else
  echo "error: sync verification failed, marketplace differs from source" >&2
  exit 1
fi
