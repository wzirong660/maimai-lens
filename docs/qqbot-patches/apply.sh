#!/usr/bin/env bash
# Apply the Maimai QQ qqbot 0.5.6 patches to a DSH profile with pnpm-installed plugin.
# Usage: ./apply.sh [--dry-run] [PROFILE]
# Default PROFILE: /home/maimai/.dsh/profiles/qqbot
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DRY=0
if [ "${1:-}" = "--dry-run" ]; then DRY=1; shift; fi
PROFILE="${1:-/home/maimai/.dsh/profiles/qqbot}"
PLUGIN="$PROFILE/node_modules/@tencent-connect/dsh-qqbot"
[ -f "$PLUGIN/package.json" ] || { echo "missing plugin: $PLUGIN" >&2; exit 2; }
VERSION="$(node -e 'console.log(require(process.argv[1]).version)' "$PLUGIN/package.json")"
[ "$VERSION" = "0.5.6" ] || { echo "expected @tencent-connect/dsh-qqbot 0.5.6, got $VERSION" >&2; exit 3; }
FILES=(
  lib/gateway/middleware-setup.js
  lib/media/send-file-tool.js
  lib/transport/outbound.js
)
if [ "$DRY" = 1 ]; then
  for f in "${FILES[@]}"; do
    if cmp -s "$HERE/files/$f" "$PLUGIN/$f"; then echo "OK       $f"; else echo "DIFFERS  $f"; fi
  done
  exit 0
fi
STAMP="$(date +%Y%m%dT%H%M%S)"
BACKUP="$PROFILE/.qqbot-patch-backups/$STAMP"
mkdir -p "$BACKUP"
for f in "${FILES[@]}"; do
  if [ -f "$PLUGIN/$f" ]; then mkdir -p "$BACKUP/$(dirname "$f")"; cp -p "$PLUGIN/$f" "$BACKUP/$f"; fi
  mkdir -p "$PLUGIN/$(dirname "$f")"
  install -m 0644 "$HERE/files/$f" "$PLUGIN/$f"
done
mkdir -p "$PLUGIN/lib/media"
install -m 0644 "$HERE/qq-command-tool.mjs" "$PLUGIN/lib/media/qq-command-tool.js"
echo "applied QQ qqbot 0.5.6 patch files; backup: $BACKUP"
echo "next: update the profile config if needed (see cordis.patch.example.yml), then restart the bot process"
