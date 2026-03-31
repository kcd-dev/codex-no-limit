"""
FastAPI 主入口
"""

import os
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from .api import router
from .auth import (
    build_auth_error,
    get_allowed_origins,
    is_auth_configured,
    is_request_authenticated,
    public_bind_allowed,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    # 启动时
    print("🚀 Codex Session Patcher Web UI 启动中...")
    yield
    # 关闭时
    print("👋 Codex Session Patcher Web UI 已关闭")


app = FastAPI(
    title="Codex Session Patcher",
    description="清理 AI 拒绝回复，恢复会话",
    version="1.0.0",
    lifespan=lifespan
)


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """保护全部 API 路由，仅放行认证接口。"""
    path = request.url.path
    if not path.startswith("/api"):
        return await call_next(request)

    if path in ("/api/auth/login", "/api/auth/status"):
        return await call_next(request)

    if not is_auth_configured():
        return build_auth_error("Web 管理密码未配置，请先设置 CODEX_PATCHER_WEB_PASSWORD 或 ~/.codex-patcher/config.json 中的 web_password_hash", status_code=503)

    if not is_request_authenticated(request):
        return build_auth_error("未认证或登录已过期", status_code=401)

    return await call_next(request)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API 路由
app.include_router(router, prefix="/api")

# 静态文件（前端构建产物）
frontend_dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
if os.path.exists(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="static")


def run_server(host: str = "127.0.0.1", port: int = 47832):
    """启动服务器"""
    import uvicorn
    if host in {"0.0.0.0", "::"} and not public_bind_allowed():
        raise ValueError("默认禁止绑定 0.0.0.0 / ::。如确需公网暴露，请显式设置环境变量 CODEX_PATCHER_ALLOW_PUBLIC=1，并自行承担暴露风险。")

    if host not in {"127.0.0.1", "localhost", "::1"} and not is_auth_configured():
        raise ValueError("未配置 Web 管理密码时，禁止监听非本机地址。")

    print(f"📍 访问地址: http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
