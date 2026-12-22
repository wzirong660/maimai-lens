#!/usr/bin/env bash
# One-command setup for the web version (macOS / Linux).
# - creates a Python 3.11 virtualenv
# - installs the web extras (numpy + nonebot-plugin-rikka-extra)
# - downloads the shared data pack from the GitHub release
# - builds web/data and generates the synthetic demo player
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
VENV="$ROOT/.venv311"
DATA_TAG="${MAIMAI_LENS_DATA_TAG:-data-v1}"
DATA_URL="${MAIMAI_LENS_DATA_URL:-https://github.com/wzirong660/maimai-lens/releases/download/${DATA_TAG}/maimai-lens-data-${DATA_TAG}.zip}"
DATA_PACK="${MAIMAI_LENS_DATA_PACK:-}"

log() { printf '\033[1;35m==>\033[0m %s\n' "$*"; }

# 1) Python 3.11 environment
if command -v uv >/dev/null 2>&1; then
  if [ ! -x "$VENV/bin/python" ]; then
    log "Creating Python 3.11 environment with uv…"
    uv venv --python 3.11 "$VENV"
  fi
  log "Installing dependencies (uv)…"
  if ! uv pip install --python "$VENV/bin/python" -e '.[web,arcade]'; then
    log "自动更新依赖（maimai-ffi）安装失败，退回到不含自动更新的 web 环境。"
    uv pip install --python "$VENV/bin/python" -e '.[web]'
  fi
else
  if ! command -v python3.11 >/dev/null 2>&1; then
    echo "需要 Python 3.11（或先安装 uv：https://docs.astral.sh/uv/）。" >&2
    exit 1
  fi
  if [ ! -x "$VENV/bin/python" ]; then
    log "Creating Python 3.11 environment…"
    python3.11 -m venv "$VENV"
  fi
  log "Installing dependencies…"
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null
  if ! "$VENV/bin/python" -m pip install -e '.[web,arcade]'; then
    log "自动更新依赖（maimai-ffi）安装失败，退回到不含自动更新的 web 环境。"
    "$VENV/bin/python" -m pip install -e '.[web]'
  fi
fi

# 2) Shared data pack (features / stats / aliases / covers / demo player)
if [ ! -f data/features.jsonl ]; then
  if [ -n "$DATA_PACK" ]; then
    log "Extracting local data pack: $DATA_PACK"
  else
    log "Downloading shared data pack (about 16 MB)…"
    DATA_PACK="/tmp/maimai-lens-data-${DATA_TAG}.zip"
    curl -L --fail --retry 3 --http1.1 -o "$DATA_PACK" "$DATA_URL"
  fi
  unzip -o -q "$DATA_PACK" -d "$ROOT"
fi
[ -f data/features.jsonl ] || { echo "数据包解压失败：缺少 data/features.jsonl" >&2; exit 1; }
mkdir -p data/players

# 3) Static data + synthetic demo player (no QR required)
log "Building web data…"
MAIMAI_LENS_DATA="$ROOT/data" "$VENV/bin/python" web/build.py
if [ ! -f data/players/demo/raw.json ]; then
  log "Generating synthetic demo player…"
  "$VENV/bin/python" scripts/make_demo.py
fi

log "Installation complete."
cat <<EOF

Start the local server:
  MAIMAI_LENS_DATA="$ROOT/data" $VENV/bin/python web/api_server.py 8765

Then open http://127.0.0.1:8765 on this machine.
For a friend-facing trial, add a shared invite code and put it behind an HTTPS tunnel:
  MAIMAI_LENS_INVITE="choose-a-secret" MAIMAI_LENS_DATA="$ROOT/data" $VENV/bin/python web/api_server.py 8765

No QR? Open the B50 page and press "用演示数据看看".
EOF
