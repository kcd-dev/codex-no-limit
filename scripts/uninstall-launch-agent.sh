#!/bin/bash
# 卸载 macOS launchd 开机自启动，并移除自动清理任务

set -euo pipefail

WEB_LABEL="com.houzi.codex-session-patcher.web"
AUTO_CLEAN_LABEL="com.houzi.codex-session-patcher.auto-clean"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
WEB_PLIST_PATH="$LAUNCH_AGENTS_DIR/$WEB_LABEL.plist"
AUTO_CLEAN_PLIST_PATH="$LAUNCH_AGENTS_DIR/$AUTO_CLEAN_LABEL.plist"
WEB_RUNTIME_DIR="$HOME/.codex-patcher/launchd"
TRASH_DIR="$WEB_RUNTIME_DIR/.trash"
UID_VALUE="$(id -u)"

mkdir -p "$TRASH_DIR"

archive_plist() {
    local plist_path="$1"
    if [ -f "$plist_path" ]; then
        local archive_path="$TRASH_DIR/$(basename "$plist_path").$(date +%Y%m%d_%H%M%S)"
        mv "$plist_path" "$archive_path"
        echo "📦 已归档 LaunchAgent：$archive_path"
    else
        echo "ℹ️ LaunchAgent 文件不存在：$plist_path"
    fi
}

launchctl bootout "gui/$UID_VALUE" "$WEB_PLIST_PATH" >/dev/null 2>&1 || true
launchctl disable "gui/$UID_VALUE/$WEB_LABEL" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID_VALUE" "$AUTO_CLEAN_PLIST_PATH" >/dev/null 2>&1 || true
launchctl disable "gui/$UID_VALUE/$AUTO_CLEAN_LABEL" >/dev/null 2>&1 || true

archive_plist "$WEB_PLIST_PATH"
archive_plist "$AUTO_CLEAN_PLIST_PATH"

echo "✅ LaunchAgent 已卸载"
