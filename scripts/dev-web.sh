#!/bin/bash
# 开发模式启动（前后端分离，支持热更新）

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo "🚀 Codex Session Patcher Web UI (开发模式)"
echo "=========================================="

# 统一选择 Python 解释器，避免 pip 和运行时落到不同版本
if command -v python &> /dev/null; then
    PYTHON_BIN="python"
elif command -v python3 &> /dev/null; then
    PYTHON_BIN="python3"
else
    echo "❌ Python 3 未安装"
    exit 1
fi

if ! command -v node &> /dev/null; then
    echo "❌ Node.js 未安装"
    exit 1
fi

# 安装 Python 依赖
echo "📦 安装 Python 依赖..."
cd "$PROJECT_DIR"
"$PYTHON_BIN" -m pip install -e ".[web]" -q

# 安装前端依赖
echo "📦 安装前端依赖..."
cd "$PROJECT_DIR/web/frontend"
if [ ! -d "node_modules" ]; then
    npm install
fi

# 启动后端（后台）
echo "🔧 启动后端服务 (端口 47832)..."
cd "$PROJECT_DIR"
"$PYTHON_BIN" -m uvicorn web.backend.main:app --host 127.0.0.1 --port 47832 &
BACKEND_PID=$!

# 等待后端启动
sleep 2

# 启动前端开发服务器
echo "🎨 启动前端开发服务器 (端口 3000)..."
cd "$PROJECT_DIR/web/frontend"
npm run dev &
FRONTEND_PID=$!

echo ""
echo "✅ 服务已启动"
echo "   前端: http://localhost:3000"
echo "   后端: http://127.0.0.1:47832"
echo "   API 文档: http://127.0.0.1:47832/docs"
echo ""
echo "按 Ctrl+C 停止所有服务"

# 捕获退出信号
trap "echo '停止服务...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" SIGINT SIGTERM

# 等待
wait
