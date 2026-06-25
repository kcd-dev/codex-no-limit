#!/bin/bash
# 每次执行一次自动清理；适合手动运行，也适合被 launchd 以 60 秒调度

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

if command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
else
    echo "❌ 未找到可用的 Python 解释器"
    exit 1
fi

FORMAT="${CODEX_PATCHER_AUTO_CLEAN_FORMAT:-codex}"
SCOPE="${CODEX_PATCHER_AUTO_CLEAN_SCOPE:-latest}"
NO_BACKUP="${CODEX_PATCHER_AUTO_CLEAN_NO_BACKUP:-0}"
BACKUP_DIR="${CODEX_PATCHER_AUTO_CLEAN_BACKUP_DIR:-/Volumes/otherdata/mac/codex/bak/sessions}"
VERBOSE_EMPTY="${CODEX_PATCHER_AUTO_CLEAN_VERBOSE_EMPTY:-0}"

ARGS=( -m codex_session_patcher.auto_clean --format "$FORMAT" )

if [ "$SCOPE" = "all" ]; then
    ARGS+=( --all )
else
    ARGS+=( --latest )
fi

case "$NO_BACKUP" in
    1|true|TRUE|yes|YES|on|ON)
        ARGS+=( --no-backup )
        ;;
esac

if [ -n "$BACKUP_DIR" ]; then
    ARGS+=( --backup-dir "$BACKUP_DIR" )
fi

if [ -t 1 ] || [ "$VERBOSE_EMPTY" = "1" ] || [ "$VERBOSE_EMPTY" = "true" ] || [ "$VERBOSE_EMPTY" = "TRUE" ] || [ "$VERBOSE_EMPTY" = "yes" ] || [ "$VERBOSE_EMPTY" = "YES" ] || [ "$VERBOSE_EMPTY" = "on" ] || [ "$VERBOSE_EMPTY" = "ON" ]; then
    ARGS+=( --verbose-empty )
fi

cd "$PROJECT_DIR"
exec "$PYTHON_BIN" "${ARGS[@]}"
