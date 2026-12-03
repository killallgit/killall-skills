import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "install-agents-md.sh"
BEGIN = "<!-- BEGIN KILLALL AGENTS.md -->"
END = "<!-- END KILLALL AGENTS.md -->"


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


def template():
    return (ROOT / "templates" / "AGENTS.md").read_text()


def test_defaults_install_both_global_files_without_touching_project(workspace):
    home, project = workspace
    result = install(workspace)
    assert result.returncode == 0, result.stderr
    assert (home / ".claude" / "CLAUDE.md").read_text() == template()
    assert (home / ".codex" / "AGENTS.md").read_text() == template()
    assert list(project.iterdir()) == []


@pytest.mark.parametrize(
    ("agent", "variable", "filename"),
    [("claude", "CLAUDE_CONFIG_DIR", "CLAUDE.md"),
     ("codex", "CODEX_HOME", "AGENTS.md")],
)
def test_global_scope_respects_config_directory_override(
    workspace, monkeypatch, tmp_path, agent, variable, filename
):
    home, project = workspace
    config = tmp_path / "custom config" / agent
    monkeypatch.setenv(variable, str(config))
    result = install(workspace, "--agent", agent)
    assert result.returncode == 0, result.stderr
    assert (config / filename).read_text() == template()
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


def test_empty_config_overrides_use_default_global_directories(workspace, monkeypatch):
    home, _ = workspace
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    monkeypatch.setenv("CODEX_HOME", "")
    result = install(workspace)
    assert result.returncode == 0, result.stderr
    assert (home / ".claude" / "CLAUDE.md").read_text() == template()
    assert (home / ".codex" / "AGENTS.md").read_text() == template()


def test_project_scope_ignores_global_config_overrides(workspace, monkeypatch, tmp_path):
    home, project = workspace
    config = tmp_path / "global config"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(config / "codex"))
    result = install(workspace, "--scope", "project")
    assert result.returncode == 0, result.stderr
    assert (project / "CLAUDE.md").read_text() == template()
    assert (project / "AGENTS.md").read_text() == template()
    assert not config.exists()
    assert list(home.iterdir()) == []


@pytest.mark.parametrize(
    ("agent", "files"),
    [("claude", ["CLAUDE.md"]), ("codex", ["AGENTS.md"]),
     ("all", ["CLAUDE.md", "AGENTS.md"]),
     ("claude,codex", ["CLAUDE.md", "AGENTS.md"])],
)
def test_project_scope_installs_only_selected_agents(workspace, agent, files):
    home, project = workspace
    result = install(workspace, "--agent", agent, "--scope", "project")
    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in project.iterdir()) == sorted(files)
    assert all((project / name).read_text() == template() for name in files)
    assert list(home.iterdir()) == []


def test_reinstall_is_idempotent_and_preserves_existing_instructions(workspace):
    home, _ = workspace
    target = home / ".codex" / "AGENTS.md"
    target.parent.mkdir()
    original = "# Project rules\n\n<!-- BEGIN BEADS CODEX SETUP -->\nKeep this.\n"
    target.write_text(original)
    assert install(workspace, "--agent", "codex").returncode == 0
    expected = original + "\n" + template()
    assert target.read_text() == expected
    assert install(workspace, "--agent", "codex").returncode == 0
    assert target.read_text() == expected


def test_update_replaces_only_the_marked_block(workspace):
    _, project = workspace
    target = project / "AGENTS.md"
    target.write_text(f"Before\n{BEGIN}\nOld rules\n{END}\nAfter\n")
    result = install(workspace, "--agent", "codex", "--scope", "project")
    assert result.returncode == 0, result.stderr
    assert target.read_text() == "Before\n" + template() + "After\n"


@pytest.mark.parametrize("args", [
    ["--agent", "other"], ["--scope", "other"], ["--unknown"],
    ["--agent"], ["--scope"], ["--agent", "claude,"],
])
def test_invalid_arguments_leave_all_destinations_untouched(workspace, args):
    home, project = workspace
    result = install(workspace, *args)
    assert result.returncode != 0
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


@pytest.mark.parametrize("content", [
    f"{BEGIN}\nUnclosed\n", f"{END}\n",
    f"{END}\n{BEGIN}\n", f"{BEGIN}\n{BEGIN}\n{END}\n",
    f"{BEGIN}\n{END}\n{BEGIN}\n{END}\n",
])
def test_malformed_markers_prevent_changes_to_either_target(workspace, content):
    _, project = workspace
    claude = project / "CLAUDE.md"
    codex = project / "AGENTS.md"
    claude.write_text("Keep Claude unchanged\n")
    codex.write_text(content)
    result = install(workspace, "--scope", "project")
    assert result.returncode != 0
    assert claude.read_text() == "Keep Claude unchanged\n"
    assert codex.read_text() == content


def test_help_does_not_install_anything(workspace):
    home, project = workspace
    result = install(workspace, "--help")
    assert result.returncode == 0
    assert "--agent" in result.stdout
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []
