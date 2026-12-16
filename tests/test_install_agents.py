import os
from pathlib import Path
import shutil
import subprocess
import tomllib

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install-agents.sh"
HOSTS = {
    "claude": ("CLAUDE_CONFIG_DIR", ".claude", ".md"),
    "codex": ("CODEX_HOME", ".codex", ".toml"),
    "pi": ("PI_CODING_AGENT_DIR", ".pi/agent", ".md"),
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    home = tmp_path / "home"
    project = tmp_path / "project with spaces"
    home.mkdir()
    project.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for variable, _, _ in HOSTS.values():
        monkeypatch.delenv(variable, raising=False)
    return home, project


def install(workspace, *args, answer=""):
    return subprocess.run(
        [str(SCRIPT), *args], cwd=workspace[1], input=answer,
        capture_output=True, text=True, env=os.environ.copy(),
    )


def sources(host):
    return sorted((ROOT / "agent-definitions" / host).glob(f"*{HOSTS[host][2]}"))


def assert_links(directory, host):
    files = sources(host)
    assert len(files) == 24
    for source in files:
        target = directory / source.name
        assert target.is_symlink()
        assert target.resolve() == source


def test_agent_definitions_are_valid_and_cover_the_same_roster():
    rosters = []
    instructions = {}
    for host in HOSTS:
        files = sources(host)
        assert len(files) == 24
        rosters.append({path.stem for path in files})
        names = []
        instructions[host] = {}
        for path in files:
            if host == "codex":
                data = tomllib.loads(path.read_text())
                body = data["developer_instructions"]
            else:
                _, frontmatter, body = path.read_text().split("---", 2)
                data = yaml.safe_load(frontmatter)
            assert body.strip()
            instructions[host][path.stem] = body.strip()
            assert data["name"]
            assert data["description"]
            names.append(data["name"])
        assert len(set(names)) == len(names)
    assert rosters[0] == rosters[1] == rosters[2]
    assert instructions["claude"] == instructions["codex"] == instructions["pi"]


def test_prompt_installs_globally(workspace):
    home, project = workspace
    result = install(workspace, answer="global\n")
    assert result.returncode == 0, result.stderr
    assert "globally or for this project" in result.stdout.lower()
    for host, (_, default, _) in HOSTS.items():
        assert_links(home / default / "agents", host)
    assert list(project.iterdir()) == []


def test_prompt_installs_for_current_project(workspace):
    home, project = workspace
    result = install(workspace, answer="project\n")
    assert result.returncode == 0, result.stderr
    for host in HOSTS:
        assert_links(project / f".{host}" / "agents", host)
    assert list(home.iterdir()) == []


@pytest.mark.parametrize("overrides", [False, True])
def test_explicit_global_scope_respects_overrides_and_empty_defaults(
    workspace, monkeypatch, tmp_path, overrides,
):
    home, project = workspace
    directories = {}
    for host, (variable, default, _) in HOSTS.items():
        directory = tmp_path / "custom config" / host if overrides else home / default
        directories[host] = directory
        monkeypatch.setenv(variable, str(directory) if overrides else "")
    result = install(workspace, "--scope", "global")
    assert result.returncode == 0, result.stderr
    for host, directory in directories.items():
        assert_links(directory / "agents", host)
    assert list(project.iterdir()) == []
    if overrides:
        assert list(home.iterdir()) == []


def test_project_scope_ignores_global_overrides(workspace, monkeypatch, tmp_path):
    home, project = workspace
    config = tmp_path / "unused config"
    for variable, _, _ in HOSTS.values():
        monkeypatch.setenv(variable, str(config))
    result = install(workspace, "--scope", "project")
    assert result.returncode == 0, result.stderr
    for host in HOSTS:
        assert_links(project / f".{host}" / "agents", host)
    assert not config.exists()
    assert list(home.iterdir()) == []


def test_identical_copies_become_links_and_reinstall_preserves_other_files(workspace):
    home, _ = workspace
    for host, (_, default, _) in HOSTS.items():
        directory = home / default / "agents"
        directory.mkdir(parents=True)
        source = sources(host)[0]
        (directory / source.name).write_bytes(source.read_bytes())
        (directory / "unrelated.txt").write_text("Keep me\n")
    for _ in range(2):
        result = install(workspace, "--scope", "global")
        assert result.returncode == 0, result.stderr
        for host, (_, default, _) in HOSTS.items():
            assert_links(home / default / "agents", host)
            assert (home / default / "agents" / "unrelated.txt").read_text() == "Keep me\n"


def test_existing_directory_link_to_sources_does_not_replace_source_files(workspace, tmp_path):
    home, project = workspace
    checkout = tmp_path / "checkout"
    (checkout / "scripts").mkdir(parents=True)
    script = checkout / "scripts/install-agents.sh"
    shutil.copy2(SCRIPT, script)
    shutil.copytree(ROOT / "agent-definitions", checkout / "agent-definitions")
    config = home / ".claude"
    config.mkdir()
    (config / "agents").symlink_to(checkout / "agent-definitions/claude", target_is_directory=True)
    result = subprocess.run(
        [str(script), "--scope", "global"], cwd=project,
        capture_output=True, text=True, env=os.environ.copy(),
    )
    assert result.returncode == 0, result.stderr
    assert (config / "agents").is_symlink()
    for source in sources("claude"):
        definition = checkout / "agent-definitions/claude" / source.name
        assert not definition.is_symlink()
        assert definition.read_bytes() == source.read_bytes()


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "broken-symlink"])
def test_conflict_stops_before_installing_any_agents(workspace, tmp_path, kind):
    home, _ = workspace
    directory = home / ".pi" / "agent" / "agents"
    directory.mkdir(parents=True)
    target = directory / sources("pi")[-1].name
    if kind == "file":
        target.write_text("Local instructions\n")
    elif kind == "directory":
        target.mkdir()
    else:
        other = tmp_path / "other"
        if kind == "symlink":
            other.write_text("Local instructions\n")
        target.symlink_to(other)
    result = install(workspace, "--scope", "global")
    assert result.returncode != 0
    assert not (home / ".claude").exists()
    assert not (home / ".codex").exists()
    assert list(directory.iterdir()) == [target]
    if kind == "file":
        assert target.read_text() == "Local instructions\n"
    elif kind == "directory":
        assert target.is_dir()
    else:
        assert target.readlink() == other


@pytest.mark.parametrize("alias", [False, True])
def test_overlapping_host_directories_fail_before_changes(workspace, monkeypatch, tmp_path, alias):
    home, project = workspace
    shared = tmp_path / "shared config"
    shared.mkdir()
    pi_config = shared
    if alias:
        pi_config = tmp_path / "config alias"
        pi_config.symlink_to(shared, target_is_directory=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(shared))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(pi_config))
    result = install(workspace, "--scope", "global")
    assert result.returncode != 0
    assert list(shared.iterdir()) == []
    assert list(home.iterdir()) == []
    assert list(project.iterdir()) == []


def test_blocked_parent_stops_before_installing_any_agents(workspace):
    home, _ = workspace
    (home / ".pi").write_text("Not a directory\n")
    result = install(workspace, "--scope", "global")
    assert result.returncode != 0
    assert sorted(path.name for path in home.iterdir()) == [".pi"]


@pytest.mark.parametrize("args,answer", [
    ([], ""), ([], "\n"), ([], "wrong\n"),
    (["--scope"], ""), (["--scope", "wrong"], ""), (["--unknown"], ""),
])
def test_invalid_input_or_eof_does_not_install(workspace, args, answer):
    result = install(workspace, *args, answer=answer)
    assert result.returncode != 0
    assert all(list(path.iterdir()) == [] for path in workspace)


def test_help_does_not_install(workspace):
    result = install(workspace, "--help")
    assert result.returncode == 0
    assert all(list(path.iterdir()) == [] for path in workspace)
