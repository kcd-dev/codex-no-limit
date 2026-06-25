#!/bin/bash
# 安装 macOS launchd 开机自启动，并额外安装每分钟自动清理任务

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
WEB_LABEL="com.houzi.codex-session-patcher.web"
AUTO_CLEAN_LABEL="com.houzi.codex-session-patcher.auto-clean"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
WEB_PLIST_PATH="$LAUNCH_AGENTS_DIR/$WEB_LABEL.plist"
AUTO_CLEAN_PLIST_PATH="$LAUNCH_AGENTS_DIR/$AUTO_CLEAN_LABEL.plist"
WEB_RUNTIME_DIR="$HOME/.codex-patcher/launchd"
AUTO_CLEAN_RUNTIME_DIR="$HOME/.codex-patcher/auto-clean"
TRASH_DIR="$WEB_RUNTIME_DIR/.trash"
WEB_STDOUT_LOG="$WEB_RUNTIME_DIR/stdout.log"
WEB_STDERR_LOG="$WEB_RUNTIME_DIR/stderr.log"
AUTO_CLEAN_STDOUT_LOG="$AUTO_CLEAN_RUNTIME_DIR/stdout.log"
AUTO_CLEAN_STDERR_LOG="$AUTO_CLEAN_RUNTIME_DIR/stderr.log"
UID_VALUE="$(id -u)"
AUTO_CLEAN_INTERVAL="${CODEX_PATCHER_AUTO_CLEAN_INTERVAL:-60}"
AUTO_CLEAN_FORMAT="${CODEX_PATCHER_AUTO_CLEAN_FORMAT:-codex}"
AUTO_CLEAN_SCOPE="${CODEX_PATCHER_AUTO_CLEAN_SCOPE:-latest}"
AUTO_CLEAN_NO_BACKUP="${CODEX_PATCHER_AUTO_CLEAN_NO_BACKUP:-0}"
AUTO_CLEAN_BACKUP_DIR="${CODEX_PATCHER_AUTO_CLEAN_BACKUP_DIR:-/Volumes/otherdata/mac/codex/bak/sessions}"

mkdir -p "$LAUNCH_AGENTS_DIR" "$WEB_RUNTIME_DIR" "$AUTO_CLEAN_RUNTIME_DIR" "$TRASH_DIR"

if ! command -v python >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then
    echo "❌ 未找到可用的 Python 解释器"
    exit 1
fi

if [ ! -f "$PROJECT_DIR/web/frontend/dist/index.html" ]; then
    echo "❌ 缺少前端构建产物：$PROJECT_DIR/web/frontend/dist/index.html"
    echo "请先在仓库根目录执行 ./scripts/start-web.sh"
    exit 1
fi

archive_plist() {
    local plist_path="$1"
    if [ -f "$plist_path" ]; then
        local backup_path="$TRASH_DIR/$(basename "$plist_path").$(date +%Y%m%d_%H%M%S)"
        mv "$plist_path" "$backup_path"
        echo "📦 已归档旧 LaunchAgent：$backup_path"
    fi
}

archive_plist "$WEB_PLIST_PATH"
archive_plist "$AUTO_CLEAN_PLIST_PATH"

cat >"$WEB_PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$WEB_LABEL</string>

  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$PROJECT_DIR/scripts/start-web-daemon.sh</string>
  </array>

  <key>WorkingDirectory</key>
  <string>$PROJECT_DIR</string>

  <key>RunAtLoad</key>
  <true/>

  <key>KeepAlive</key>
  <true/>

  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>

  <key>StandardOutPath</key>
  <string>$WEB_STDOUT_LOG</string>

  <key>StandardErrorPath</key>
  <string>$WEB_STDERR_LOG</string>
</dict>
</plist>
EOF

cat >"$AUTO_CLEAN_PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$AUTO_CLEAN_LABEL</string>

  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$PROJECT_DIR/scripts/auto-clean-sessions.sh</string>
  </array>

  <key>WorkingDirectory</key>
  <string>$PROJECT_DIR</string>

  <key>RunAtLoad</key>
  <true/>

  <key>StartInterval</key>
  <integer>$AUTO_CLEAN_INTERVAL</integer>

  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>CODEX_PATCHER_AUTO_CLEAN_FORMAT</key>
    <string>$AUTO_CLEAN_FORMAT</string>
    <key>CODEX_PATCHER_AUTO_CLEAN_SCOPE</key>
    <string>$AUTO_CLEAN_SCOPE</string>
    <key>CODEX_PATCHER_AUTO_CLEAN_NO_BACKUP</key>
    <string>$AUTO_CLEAN_NO_BACKUP</string>
    <key>CODEX_PATCHER_AUTO_CLEAN_BACKUP_DIR</key>
    <string>$AUTO_CLEAN_BACKUP_DIR</string>
  </dict>

  <key>StandardOutPath</key>
  <string>$AUTO_CLEAN_STDOUT_LOG</string>

  <key>StandardErrorPath</key>
  <string>$AUTO_CLEAN_STDERR_LOG</string>
</dict>
</plist>
EOF

launchctl bootout "gui/$UID_VALUE" "$WEB_PLIST_PATH" >/dev/null 2>&1 || true
launchctl enable "gui/$UID_VALUE/$WEB_LABEL"
launchctl bootstrap "gui/$UID_VALUE" "$WEB_PLIST_PATH"
launchctl kickstart -k "gui/$UID_VALUE/$WEB_LABEL"

launchctl bootout "gui/$UID_VALUE" "$AUTO_CLEAN_PLIST_PATH" >/dev/null 2>&1 || true
launchctl enable "gui/$UID_VALUE/$AUTO_CLEAN_LABEL"
launchctl bootstrap "gui/$UID_VALUE" "$AUTO_CLEAN_PLIST_PATH"
launchctl kickstart -k "gui/$UID_VALUE/$AUTO_CLEAN_LABEL"

echo "✅ LaunchAgent 已安装并启动"
echo "Web 标签: $WEB_LABEL"
echo "Web 配置: $WEB_PLIST_PATH"
echo "Web 标准输出日志: $WEB_STDOUT_LOG"
echo "Web 标准错误日志: $WEB_STDERR_LOG"
echo "自动清理标签: $AUTO_CLEAN_LABEL"
echo "自动清理配置: $AUTO_CLEAN_PLIST_PATH"
echo "自动清理频率: ${AUTO_CLEAN_INTERVAL}s"
echo "自动清理格式: $AUTO_CLEAN_FORMAT"
echo "自动清理范围: $AUTO_CLEAN_SCOPE"
echo "自动清理备份目录: $AUTO_CLEAN_BACKUP_DIR"
echo "自动清理标准输出日志: $AUTO_CLEAN_STDOUT_LOG"
echo "自动清理标准错误日志: $AUTO_CLEAN_STDERR_LOG"
