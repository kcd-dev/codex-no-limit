from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Optional

from fastapi import Request, WebSocket
from fastapi.responses import JSONResponse

DEFAULT_CONFIG_FILE = os.path.expanduser('~/.codex-patcher/config.json')
COOKIE_NAME = 'csp_session'
MASKED_SECRET = '__MASKED__'
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60
DEFAULT_ALLOWED_ORIGINS = [
    'http://127.0.0.1:3000',
    'http://localhost:3000',
    'http://127.0.0.1:8080',
    'http://localhost:8080',
    'http://127.0.0.1:47832',
    'http://localhost:47832',
]


def _load_raw_config() -> dict[str, Any]:
    if not os.path.exists(DEFAULT_CONFIG_FILE):
        return {}
    try:
        with open(DEFAULT_CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def mask_secret(secret: str) -> str:
    if not secret:
        return ''
    return MASKED_SECRET


def hash_password(password: str, salt: Optional[str] = None, iterations: int = 200_000) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
    return f'pbkdf2_sha256${iterations}${salt}${base64.urlsafe_b64encode(digest).decode("ascii")}'


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_str, salt, digest = stored_hash.split('$', 3)
        if algorithm != 'pbkdf2_sha256':
            return False
        expected = hash_password(password, salt=salt, iterations=int(iterations_str))
        return hmac.compare_digest(expected, stored_hash)
    except Exception:
        return False


def _get_password_material() -> tuple[Optional[str], Optional[str]]:
    env_password = os.getenv('CODEX_PATCHER_WEB_PASSWORD', '').strip()
    if env_password:
        return ('plain', env_password)
    cfg = _load_raw_config()
    stored_hash = str(cfg.get('web_password_hash', '') or '').strip()
    if stored_hash:
        return ('hash', stored_hash)
    return (None, None)


def is_auth_configured() -> bool:
    kind, value = _get_password_material()
    return bool(kind and value)


def verify_login_password(password: str) -> bool:
    kind, value = _get_password_material()
    if not kind or not value:
        return False
    if kind == 'plain':
        return hmac.compare_digest(password, value)
    return verify_password(password, value)


def _get_cookie_secret() -> bytes:
    kind, value = _get_password_material()
    if not kind or not value:
        raise RuntimeError('Web 认证密码未配置')
    raw = f'{kind}:{value}'.encode('utf-8')
    return hashlib.sha256(raw).digest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _b64url_decode(data: str) -> bytes:
    padding = '=' * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token() -> str:
    payload = {
        'exp': int(time.time()) + SESSION_TTL_SECONDS,
        'iat': int(time.time()),
        'nonce': secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    payload_b64 = _b64url_encode(payload_bytes)
    signature = hmac.new(_get_cookie_secret(), payload_b64.encode('ascii'), hashlib.sha256).digest()
    return f'{payload_b64}.{_b64url_encode(signature)}'


def verify_session_token(token: str) -> bool:
    try:
        payload_b64, signature_b64 = token.split('.', 1)
        expected_sig = hmac.new(_get_cookie_secret(), payload_b64.encode('ascii'), hashlib.sha256).digest()
        actual_sig = _b64url_decode(signature_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return False
        payload = json.loads(_b64url_decode(payload_b64).decode('utf-8'))
        return int(payload.get('exp', 0)) > int(time.time())
    except Exception:
        return False


def is_request_authenticated(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME, '')
    return bool(token) and verify_session_token(token)


def is_websocket_authenticated(websocket: WebSocket) -> bool:
    cookie_header = websocket.headers.get('cookie', '')
    if not cookie_header:
        return False
    cookies = {}
    for part in cookie_header.split(';'):
        if '=' not in part:
            continue
        key, value = part.split('=', 1)
        cookies[key.strip()] = value.strip()
    token = cookies.get(COOKIE_NAME, '')
    return bool(token) and verify_session_token(token)


def get_allowed_origins() -> list[str]:
    env_value = os.getenv('CODEX_PATCHER_ALLOWED_ORIGINS', '').strip()
    if env_value:
        return [item.strip() for item in env_value.split(',') if item.strip()]
    cfg = _load_raw_config()
    value = cfg.get('web_allowed_origins') or []
    if isinstance(value, list):
        result = [str(item).strip() for item in value if str(item).strip()]
        if result:
            return result
    return DEFAULT_ALLOWED_ORIGINS.copy()


def is_origin_allowed(origin: Optional[str]) -> bool:
    if not origin:
        return False
    return origin in get_allowed_origins()


def build_auth_error(detail: str, status_code: int = 401) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={'detail': detail})


def public_bind_allowed() -> bool:
    return os.getenv('CODEX_PATCHER_ALLOW_PUBLIC', '').strip() == '1'
