#!/bin/bash
# launchd 专用后台启动脚本：只启动已准备好的后端服务，不重复安装依赖或构建前端

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PORT=47832

# 统一选择 Python 解释器，避免 pip 和运行时落到不同版本
if command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
else
    echo "❌ 未找到可用的 Python 解释器"
    exit 1
fi

cd "$PROJECT_DIR"

if [ ! -f "$PROJECT_DIR/web/frontend/dist/index.html" ]; then
    echo "❌ 缺少前端构建产物：$PROJECT_DIR/web/frontend/dist/index.html"
    echo "请先在仓库根目录执行 ./scripts/start-web.sh 或手动构建前端"
    exit 1
fi

is_our_web_process() {
    local pid="$1"
    local cmd=""
    cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    [[ "$cmd" == *"web.backend.main"* ]] || [[ "$cmd" == *"uvicorn web.backend.main:app"* ]]
}

collect_listener_pids() {
    lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | sort -u
}

reclaim_port_for_launchd() {
    local listener_pids
    listener_pids="$(collect_listener_pids || true)"
    [ -z "$listener_pids" ] && return 0

    local safe_pids=""
    local unsafe_pids=""
    local pid
    while IFS= read -r pid; do
        [ -z "$pid" ] && continue
        if is_our_web_process "$pid"; then
            safe_pids="$safe_pids $pid"
        else
            unsafe_pids="$unsafe_pids $pid"
        fi
    done <<EOF
$listener_pids
EOF

    if [ -n "$unsafe_pids" ]; then
        echo "❌ 端口 127.0.0.1:$PORT 已被非 codex-session-patcher 进程占用：$unsafe_pids"
        echo "请先手动处理该端口占用，再重新启动 LaunchAgent"
        exit 1
    fi

    if [ -n "$safe_pids" ]; then
        echo "⚠️ 检测到旧的 codex-session-patcher 实例占用 127.0.0.1:$PORT，准备由 launchd 接管：$safe_pids"
        # shellcheck disable=SC2086
        kill $safe_pids 2>/dev/null || true

        local i
        for i in 1 2 3 4 5 6 7 8 9 10; do
            sleep 1
            if [ -z "$(collect_listener_pids || true)" ]; then
                echo "✓ 旧实例已停止，端口已释放"
                return 0
            fi
        done

        echo "⚠️ 旧实例在 10 秒内未退出，执行强制终止"
        # shellcheck disable=SC2086
        kill -9 $safe_pids 2>/dev/null || true
        sleep 1

        if [ -n "$(collect_listener_pids || true)" ]; then
            echo "❌ 端口 127.0.0.1:$PORT 仍未释放，launchd 接管失败"
            exit 1
        fi

        echo "✓ 已强制回收旧实例，端口已释放"
    fi
}

"$PYTHON_BIN" - <<'PY'
mods = ['fastapi', 'uvicorn', 'websockets', 'httpx', 'pydantic']
for mod in mods:
    __import__(mod)
print("✅ Python Web 依赖检查通过")
PY

reclaim_port_for_launchd

echo "🚀 以 launchd 后台模式启动 codex-session-patcher"
exec "$PYTHON_BIN" -m web.backend.main
