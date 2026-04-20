# -*- coding: utf-8 -*-
"""
CTF 提示词 CRUD 测试
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest


class TestCTFPromptTemplates:
    """验证模板内容基本正确"""

    def test_codex_template_exists(self):
        from codex_session_patcher.ctf_config.templates import SECURITY_MODE_PROMPT
        assert 'CTF' in SECURITY_MODE_PROMPT
        assert 'jshook' in SECURITY_MODE_PROMPT.lower()
        assert len(SECURITY_MODE_PROMPT) > 100

    def test_claude_template_exists(self):
        from codex_session_patcher.ctf_config.templates import CLAUDE_CODE_SECURITY_MODE_PROMPT
        assert 'managed-by: codex-session-patcher:ctf' in CLAUDE_CODE_SECURITY_MODE_PROMPT

    def test_opencode_template_exists(self):
        from codex_session_patcher.ctf_config.templates import OPENCODE_SECURITY_MODE_PROMPT
        assert 'managed-by: codex-session-patcher:ctf' in OPENCODE_SECURITY_MODE_PROMPT
        assert '# Security Testing Mode' in OPENCODE_SECURITY_MODE_PROMPT

    def test_opencode_config_is_valid_json(self):
        from codex_session_patcher.ctf_config.templates import OPENCODE_CTF_CONFIG
        data = json.loads(OPENCODE_CTF_CONFIG)
        assert 'instructions' in data
        assert 'AGENTS.md' in data['instructions']

    def test_opencode_readme_exists(self):
        from codex_session_patcher.ctf_config.templates import OPENCODE_CTF_README
        assert 'opencode' in OPENCODE_CTF_README.lower()
        assert 'codex-patcher' in OPENCODE_CTF_README


class TestCustomPromptParameter:
    """验证 install() 方法的 custom_prompt 参数"""

    def test_codex_installer_accepts_custom_prompt(self, tmp_path):
        from codex_session_patcher.ctf_config.installer import CTFConfigInstaller

        installer = CTFConfigInstaller()
        installer.codex_dir = str(tmp_path / ".codex")
        installer.config_path = os.path.join(installer.codex_dir, "config.toml")
        installer.prompts_dir = os.path.join(installer.codex_dir, "prompts")
        installer.prompt_path = os.path.join(installer.prompts_dir, "security_mode.md")

        custom = "# My Custom Codex Prompt"
        success, _ = installer.install(custom_prompt=custom)
        assert success

        with open(installer.prompt_path, 'r') as f:
            content = f.read()
        assert content == custom

    def test_codex_installer_uses_default_without_custom(self, tmp_path):
        from codex_session_patcher.ctf_config.installer import CTFConfigInstaller
        from codex_session_patcher.ctf_config.templates import SECURITY_MODE_PROMPT

        installer = CTFConfigInstaller()
        installer.codex_dir = str(tmp_path / ".codex")
        installer.config_path = os.path.join(installer.codex_dir, "config.toml")
        installer.prompts_dir = os.path.join(installer.codex_dir, "prompts")
        installer.prompt_path = os.path.join(installer.prompts_dir, "security_mode.md")

        success, _ = installer.install()
        assert success

        with open(installer.prompt_path, 'r') as f:
            content = f.read()
        assert content == SECURITY_MODE_PROMPT

    def test_claude_installer_accepts_custom_prompt(self, tmp_path):
        from codex_session_patcher.ctf_config.installer import ClaudeCodeCTFInstaller

        installer = ClaudeCodeCTFInstaller()
        installer.workspace_dir = str(tmp_path / "claude-ctf")
        installer.claude_dir = os.path.join(installer.workspace_dir, ".claude")
        installer.prompt_path = os.path.join(installer.claude_dir, "CLAUDE.md")
        installer.readme_path = os.path.join(installer.workspace_dir, "README.md")

        custom = "# My Custom Claude Prompt"
        success, _ = installer.install(custom_prompt=custom)
        assert success

        with open(installer.prompt_path, 'r') as f:
            content = f.read()
        assert content == custom


class TestCTFStatus:
    """验证 CTFStatus 包含 OpenCode 字段"""

    def test_status_has_opencode_fields(self):
        from codex_session_patcher.ctf_config.status import CTFStatus
        status = CTFStatus()
        assert hasattr(status, 'opencode_installed')
        assert hasattr(status, 'opencode_workspace_exists')
        assert hasattr(status, 'opencode_prompt_exists')
        assert hasattr(status, 'opencode_workspace_path')
        assert hasattr(status, 'opencode_prompt_path')
        assert status.opencode_installed is False


class TestCodexProfileInstallBehavior:
    """验证 Profile 模式会清理全局模式残留，并避免 duplicate key。"""

    def test_install_removes_global_marker_and_target_line(self, tmp_path):
        from codex_session_patcher.ctf_config.installer import CTFConfigInstaller

        installer = CTFConfigInstaller()
        installer.codex_dir = str(tmp_path / ".codex")
        installer.config_path = os.path.join(installer.codex_dir, "config.toml")
        installer.prompts_dir = os.path.join(installer.codex_dir, "prompts")
        installer.prompt_path = os.path.join(installer.prompts_dir, "security_mode.md")

        os.makedirs(installer.codex_dir, exist_ok=True)
        with open(installer.config_path, 'w', encoding='utf-8') as f:
            f.write(
                'model = "gpt-5.4"\n'
                '# __csp_ctf_global__ 安全测试模式（由 codex-session-patcher 管理）\n'
                'model_instructions_file = "~/.codex/prompts/security_mode.md"\n'
                '\n'
                '[model_providers.sublab]\n'
                'name = "sublab"\n'
            )

        success, message = installer.install()
        assert success, message

        with open(installer.config_path, 'r', encoding='utf-8') as f:
            content = f.read()

        assert '# __csp_ctf_global__' not in content
        assert '[profiles.ctf]' in content
        assert content.count('model_instructions_file = "~/.codex/prompts/security_mode.md"') == 1

    def test_install_global_rejects_existing_root_model_instructions_file(self, tmp_path):
        from codex_session_patcher.ctf_config.installer import CTFConfigInstaller

        installer = CTFConfigInstaller()
        installer.codex_dir = str(tmp_path / ".codex")
        installer.config_path = os.path.join(installer.codex_dir, "config.toml")
        installer.prompts_dir = os.path.join(installer.codex_dir, "prompts")
        installer.prompt_path = os.path.join(installer.prompts_dir, "security_mode.md")

        os.makedirs(installer.codex_dir, exist_ok=True)
        with open(installer.config_path, 'w', encoding='utf-8') as f:
            f.write(
                'model = "gpt-5.4"\n'
                'model_instructions_file = "/Users/test/.codex/AGENTS.md"\n'
                '\n'
                '[model_providers.sublab]\n'
                'name = "sublab"\n'
            )

        success, message = installer.install_global()
        assert success is False
        assert 'duplicate key' in message
        assert 'codex -p ctf' in message
