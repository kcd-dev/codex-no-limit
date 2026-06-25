# -*- coding: utf-8 -*-
"""
自动清理入口：供 launchd 或手动脚本定时扫描并清理拒绝会话。
"""
from __future__ import annotations

import argparse
import fcntl
import os
import shutil
import sys
from datetime import datetime
from typing import Optional
import json as _json

from .core import (
    OpenCodeDBAdapter,
    RefusalDetector,
    SessionFormat,
    SessionParser,
    clean_session_jsonl,
    MOCK_RESPONSE,
)
from .core.patcher import save_session_jsonl
from .core.sqlite_adapter import DEFAULT_OPENCODE_DB

DEFAULT_CONFIG_FILE = os.path.expanduser("~/.codex-patcher/config.json")
DEFAULT_AUTO_CLEAN_BACKUP_DIR = "/Volumes/otherdata/mac/codex/bak/sessions"


def load_config() -> dict:
    """加载 Web UI 保存的共享配置。"""
    if os.path.exists(DEFAULT_CONFIG_FILE):
        try:
            with open(DEFAULT_CONFIG_FILE, "r", encoding="utf-8") as file:
                return _json.load(file)
        except Exception:
            return {}
    return {}


def now_str() -> str:
    """返回统一日志时间。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def resolve_session_format(format_name: str) -> SessionFormat:
    """解析格式参数。"""
    mapping = {
        "codex": SessionFormat.CODEX,
        "claude-code": SessionFormat.CLAUDE_CODE,
        "opencode": SessionFormat.OPENCODE,
        "auto": SessionFormat.CODEX,
    }
    return mapping[format_name]


def summarize_changes(changes) -> str:
    """将修改摘要压成一行日志，便于定时任务查看。"""
    replace_count = sum(1 for change in changes if change.change_type == "replace")
    delete_count = sum(1 for change in changes if change.change_type == "delete")
    thinking_count = sum(1 for change in changes if change.change_type == "remove_thinking")

    parts = []
    if replace_count:
        parts.append(f"替换拒绝回复 {replace_count}")
    if delete_count:
        parts.append(f"删除推理行 {delete_count}")
    if thinking_count:
        parts.append(f"移除 thinking {thinking_count}")
    return "，".join(parts) if parts else "无可见变更"


def session_label(session) -> str:
    """构造会话展示标签。"""
    label = session.session_id
    if getattr(session, "project_path", None):
        label = f"{label} ({session.project_path})"
    return label


def acquire_lock(lock_path: str):
    """用 flock 防止 launchd 定时任务重叠执行。"""
    lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        return None

    os.ftruncate(lock_fd, 0)
    os.write(lock_fd, str(os.getpid()).encode("utf-8"))
    return lock_fd


def iter_target_sessions(sessions, scope: str):
    """根据 latest/all 策略选择目标会话。"""
    if scope == "all":
        return sessions
    return sessions[:1]


def resolve_backup_dir(backup_dir: Optional[str] = None) -> str:
    """解析自动清理 JSONL 备份目录。"""
    configured = (
        backup_dir
        or os.environ.get("CODEX_PATCHER_AUTO_CLEAN_BACKUP_DIR")
        or DEFAULT_AUTO_CLEAN_BACKUP_DIR
    )
    return os.path.expanduser(configured)


def build_session_backup_path(
    session_path: str,
    session_root: str,
    backup_dir: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> str:
    """按原 sessions 相对目录生成外置备份路径。"""
    backup_root = resolve_backup_dir(backup_dir)
    timestamp = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")

    session_real = os.path.realpath(os.path.expanduser(session_path))
    root_real = os.path.realpath(os.path.expanduser(session_root))
    try:
        if os.path.commonpath([session_real, root_real]) == root_real:
            relative_path = os.path.relpath(session_real, root_real)
        else:
            relative_path = session_real.lstrip(os.sep)
    except ValueError:
        relative_path = session_real.lstrip(os.sep)

    return os.path.join(backup_root, f"{relative_path}.{timestamp}.bak")


def copy_session_backup(session_path: str, session_root: str, backup_dir: Optional[str] = None) -> str:
    """复制 JSONL 会话备份到统一备份目录。"""
    backup_path = build_session_backup_path(session_path, session_root, backup_dir)
    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
    shutil.copy2(session_path, backup_path)
    return backup_path


def process_jsonl_sessions(
    session_format: SessionFormat,
    scope: str,
    no_backup: bool,
    verbose_empty: bool,
    detector: RefusalDetector,
    mock_response: str,
    backup_dir: Optional[str] = None,
) -> int:
    """处理 Codex / Claude Code 的 JSONL 会话。"""
    session_parser = SessionParser(session_format=session_format)
    session_root = os.path.expanduser(session_parser.session_dir)
    sessions = session_parser.list_sessions()
    if not sessions:
        if verbose_empty:
            print(f"[{now_str()}] 未找到会话文件：{os.path.expanduser(session_parser.session_dir)}")
        return 0

    total_modified = 0
    for session in iter_target_sessions(sessions, scope):
        try:
            lines = session_parser.parse_session_jsonl(session.path)
            cleaned_lines, modified, changes = clean_session_jsonl(
                lines,
                detector,
                show_content=False,
                mock_response=mock_response,
                session_format=session.format,
            )
        except Exception as exc:
            print(f"[{now_str()}] 自动清理失败：{session_label(session)}，原因：{exc}", file=sys.stderr)
            continue

        if not modified:
            continue

        backup_path = None
        if not no_backup:
            try:
                backup_path = copy_session_backup(session.path, session_root, backup_dir)
            except Exception as exc:
                print(
                    f"[{now_str()}] 备份失败，已跳过本轮修改：{session_label(session)}，原因：{exc}",
                    file=sys.stderr,
                )
                continue

        save_session_jsonl(cleaned_lines, session.path)
        summary = summarize_changes(changes)
        print(f"[{now_str()}] 已自动清理 {session_label(session)}：{summary}")
        if backup_path:
            print(f"[{now_str()}] 备份已写入：{backup_path}")
        total_modified += 1

    if total_modified == 0 and verbose_empty:
        print(f"[{now_str()}] 本轮无新增拒绝会话")
    return total_modified


def process_opencode_sessions(
    scope: str,
    no_backup: bool,
    verbose_empty: bool,
    detector: RefusalDetector,
    mock_response: str,
    db_path: str,
) -> int:
    """处理 OpenCode SQLite 会话。"""
    if not os.path.exists(db_path):
        if verbose_empty:
            print(f"[{now_str()}] 未找到 OpenCode 数据库：{db_path}")
        return 0

    adapter = OpenCodeDBAdapter(db_path)
    sessions = adapter.list_sessions()
    if not sessions:
        if verbose_empty:
            print(f"[{now_str()}] OpenCode 当前没有会话")
        return 0

    total_modified = 0
    for session in iter_target_sessions(sessions, scope):
        try:
            lines = adapter.load_session_messages(session.session_id)
            cleaned_lines, modified, changes = clean_session_jsonl(
                lines,
                detector,
                show_content=False,
                mock_response=mock_response,
                session_format=SessionFormat.OPENCODE,
            )
        except Exception as exc:
            print(f"[{now_str()}] 自动清理 OpenCode 失败：{session.session_id}，原因：{exc}", file=sys.stderr)
            continue

        if not modified:
            continue

        backup_path = None
        if not no_backup:
            backup_path = adapter.backup_database()

        adapter.save_session_messages(session.session_id, cleaned_lines)
        summary = summarize_changes(changes)
        print(f"[{now_str()}] 已自动清理 OpenCode 会话 {session.session_id}：{summary}")
        if backup_path:
            print(f"[{now_str()}] 数据库备份已写入：{backup_path}")
        total_modified += 1

    if total_modified == 0 and verbose_empty:
        print(f"[{now_str()}] 本轮无新增拒绝会话")
    return total_modified


def run_auto_clean_once(
    format_name: str = "codex",
    scope: str = "latest",
    no_backup: bool = False,
    verbose_empty: bool = False,
    backup_dir: Optional[str] = None,
) -> int:
    """执行一次自动清理。"""
    config = load_config()
    mock_response = config.get("mock_response", MOCK_RESPONSE)
    custom_keywords = config.get("custom_keywords", None)
    detector = RefusalDetector(custom_keywords)
    session_format = resolve_session_format(format_name)

    if session_format == SessionFormat.OPENCODE:
        return process_opencode_sessions(
            scope=scope,
            no_backup=no_backup,
            verbose_empty=verbose_empty,
            detector=detector,
            mock_response=mock_response,
            db_path=DEFAULT_OPENCODE_DB,
        )

    return process_jsonl_sessions(
        session_format=session_format,
        scope=scope,
        no_backup=no_backup,
        verbose_empty=verbose_empty,
        detector=detector,
        mock_response=mock_response,
        backup_dir=backup_dir,
    )


def main():
    """自动清理 CLI。"""
    parser = argparse.ArgumentParser(description="定时自动清理拒绝会话")
    parser.add_argument(
        "--format",
        choices=["codex", "claude-code", "opencode", "auto"],
        default="codex",
        help="会话格式，默认 codex",
    )
    parser.add_argument("--latest", action="store_true", help="只处理最新会话")
    parser.add_argument("--all", action="store_true", help="处理全部会话")
    parser.add_argument("--no-backup", action="store_true", help="跳过备份")
    parser.add_argument(
        "--backup-dir",
        default=None,
        help=f"JSONL 备份目录，默认 {DEFAULT_AUTO_CLEAN_BACKUP_DIR}",
    )
    parser.add_argument("--verbose-empty", action="store_true", help="无变更时也输出状态")
    args = parser.parse_args()

    scope = "all" if args.all else "latest"

    runtime_dir = os.path.expanduser("~/.codex-patcher/auto-clean")
    os.makedirs(runtime_dir, exist_ok=True)
    lock_fd = acquire_lock(os.path.join(runtime_dir, "auto-clean.lock"))
    if lock_fd is None:
        if args.verbose_empty:
            print(f"[{now_str()}] 上一轮自动清理仍在执行，跳过本次")
        return

    try:
        run_auto_clean_once(
            format_name=args.format,
            scope=scope,
            no_backup=args.no_backup,
            verbose_empty=args.verbose_empty,
            backup_dir=args.backup_dir,
        )
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    main()
