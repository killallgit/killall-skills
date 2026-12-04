import json
import os
from pathlib import Path
import stat
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "install-hooks.sh"
HOOK_SOURCE = ROOT / "hooks" / "task_lint.py"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    for variable in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(variable, raising=False)
    home = tmp_path / "home"
    project = tmp_path / "project"
    home.mkdir()
    project.mkdir()
    return home, project


def install(workspace, *args):
    home, project = workspace
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=project,
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
    )


def test_defaults_install_both_global_hooks_without_touching_project(workspace):
    home, project = workspace

    result = install(workspace)

    assert result.returncode == 0, result.stderr
    claude_hook = home / ".claude" / "hooks" / "task_lint.py"
    codex_hook = home / ".codex" / "hooks" / "task_lint.py"
    assert claude_hook.read_text() == HOOK_SOURCE.read_text()
    assert codex_hook.read_text() == HOOK_SOURCE.read_text()
    assert claude_hook.stat().st_mode & stat.S_IXUSR
    assert codex_hook.stat().st_mode & stat.S_IXUSR

    claude_settings = json.loads((home / ".claude" / "settings.json").read_text())
    codex_hooks = json.loads((home / ".codex" / "hooks.json").read_text())
    assert claude_settings == {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "Edit|Write|MultiEdit",
                    "hooks": [
                        {
                            "type": "command",
                            "command": 'python3 "$HOME/.claude/hooks/task_lint.py"',
                        }
                    ],
                }
            ]
        }
    }
    assert codex_hooks == {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "apply_patch|Edit|Write",
                    "hooks": [
                        {
                            "type": "command",
                            "command": 'python3 "$HOME/.codex/hooks/task_lint.py"',
                        }
                    ],
                }
            ]
        }
    }
    assert list(project.iterdir()) == []


@pytest.mark.parametrize(
    ("agent", "variable", "config_name"),
    [("claude", "CLAUDE_CONFIG_DIR", "settings.json"),
     ("codex", "CODEX_HOME", "hooks.json")],
)
def test_global_scope_respects_config_directory_override(
    workspace, monkeypatch, tmp_path, agent, variable, config_name
):
    home, project = workspace
    config_dir = tmp_path / "custom config" / agent
    monkeypatch.setenv(variable, str(config_dir))

    result = install(workspace, "--agent", agent)

    assert result.returncode == 0, result.stderr
    installed_hook = config_dir / "hooks" / "task_lint.py"
    assert installed_hook.is_file()
    config = json.loads((config_dir / config_name).read_text())
    command = config["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
    assert str(installed_hook) in command
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


def test_empty_config_overrides_use_default_global_directories(workspace, monkeypatch):
    home, _ = workspace
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    monkeypatch.setenv("CODEX_HOME", "")

    result = install(workspace)

    assert result.returncode == 0, result.stderr
    assert (home / ".claude" / "settings.json").is_file()
    assert (home / ".codex" / "hooks.json").is_file()


def test_project_scope_ignores_global_overrides_and_uses_portable_commands(
    workspace, monkeypatch, tmp_path
):
    home, project = workspace
    global_dir = tmp_path / "global config"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(global_dir / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(global_dir / "codex"))

    result = install(workspace, "--scope", "project")

    assert result.returncode == 0, result.stderr
    claude_settings = json.loads((project / ".claude" / "settings.json").read_text())
    codex_hooks = json.loads((project / ".codex" / "hooks.json").read_text())
    assert claude_settings["hooks"]["PostToolUse"][0]["hooks"][0]["command"] == (
        'python3 "${CLAUDE_PROJECT_DIR}/.claude/hooks/task_lint.py"'
    )
    assert codex_hooks["hooks"]["PostToolUse"][0]["hooks"][0]["command"] == (
        'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)/.codex/hooks/task_lint.py"'
    )
    assert (project / ".claude" / "hooks" / "task_lint.py").is_file()
    assert (project / ".codex" / "hooks" / "task_lint.py").is_file()
    assert not global_dir.exists()
    assert list(home.iterdir()) == []


def test_reinstall_is_idempotent_and_preserves_existing_settings_and_hooks(workspace):
    home, _ = workspace
    claude_dir = home / ".claude"
    claude_dir.mkdir()
    settings_path = claude_dir / "settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "model": "sonnet",
                "hooks": {
                    "PreToolUse": [
                        {
                            "matcher": "Bash",
                            "hooks": [{"type": "command", "command": "echo guard"}],
                        }
                    ],
                    "PostToolUse": [
                        {
                            "matcher": "Bash",
                            "hooks": [{"type": "command", "command": "echo audit"}],
                        }
                    ],
                },
            },
            indent=2,
        )
        + "\n"
    )

    first = install(workspace, "--agent", "claude")
    second = install(workspace, "--agent", "claude")

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    data = json.loads(settings_path.read_text())
    assert data["model"] == "sonnet"
    assert data["hooks"]["PreToolUse"][0]["matcher"] == "Bash"
    assert len(data["hooks"]["PostToolUse"]) == 2
    assert data["hooks"]["PostToolUse"][0]["matcher"] == "Bash"
    assert data["hooks"]["PostToolUse"][1]["matcher"] == "Edit|Write|MultiEdit"


@pytest.mark.parametrize(
    "args",
    [
        ["--agent", "other"],
        ["--scope", "other"],
        ["--unknown"],
        ["--agent"],
        ["--scope"],
        ["--agent", "claude,"],
    ],
)
def test_invalid_arguments_leave_all_destinations_untouched(workspace, args):
    home, project = workspace

    result = install(workspace, *args)

    assert result.returncode != 0
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


@pytest.mark.parametrize(
    "bad_content",
    [
        "{invalid json",
        "[]",
        '{"hooks": "not-an-object"}',
        '{"hooks": {"PostToolUse": "not-a-list"}}',
        '{"hooks": {"PostToolUse": ["not-an-object"]}}',
    ],
)
def test_malformed_config_aborts_before_modifying_any_target(workspace, bad_content):
    _, project = workspace
    claude_dir = project / ".claude"
    codex_dir = project / ".codex"
    claude_dir.mkdir()
    codex_dir.mkdir()
    claude_settings = claude_dir / "settings.json"
    codex_hooks = codex_dir / "hooks.json"
    claude_settings.write_text('{"keep": true}\n')
    codex_hooks.write_text(bad_content)

    result = install(workspace, "--scope", "project")

    assert result.returncode != 0
    assert claude_settings.read_text() == '{"keep": true}\n'
    assert codex_hooks.read_text() == bad_content
    assert not (claude_dir / "hooks").exists()
    assert not (codex_dir / "hooks").exists()


def test_help_does_not_install_anything(workspace):
    home, project = workspace

    result = install(workspace, "--help")

    assert result.returncode == 0
    assert "--agent" in result.stdout
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


@pytest.mark.parametrize(
    ("agent", "dirs"),
    [
        ("claude", [".claude"]),
        ("codex", [".codex"]),
        ("all", [".claude", ".codex"]),
        ("claude,codex", [".claude", ".codex"]),
        ("codex,claude", [".claude", ".codex"]),
    ],
)
def test_project_scope_installs_only_selected_agents(workspace, agent, dirs):
    home, project = workspace

    result = install(workspace, "--agent", agent, "--scope", "project")

    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in project.iterdir()) == sorted(dirs)
    assert list(home.iterdir()) == []


def test_installed_hook_command_executes_end_to_end_with_spaces_in_config_dir(
    workspace, monkeypatch, tmp_path
):
    _, project = workspace
    config_dir = tmp_path / "dir with spaces" / "claude"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
    assert install(workspace, "--agent", "claude").returncode == 0

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_task = bin_dir / "task"
    fake_task.write_text(
        "#!/usr/bin/env bash\n"
        'if [[ "${1:-}" == "--summary" ]]; then exit 0; fi\n'
        'echo "lint error on $3"\n'
        "exit 1\n"
    )
    fake_task.chmod(0o755)
    edited = project / "app.py"
    edited.write_text("x = 1\n")

    settings = json.loads((config_dir / "settings.json").read_text())
    command = settings["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
    run = subprocess.run(
        ["bash", "-c", command],
        input=json.dumps({"cwd": str(project), "tool_name": "Edit", "tool_input": {"file_path": str(edited)}}),
        env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )

    assert run.returncode == 2
    assert f"lint error on {edited}" in run.stderr

