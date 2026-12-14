"""Distribution checks against real CLIs; no model calls or account credentials."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def run(args, *, cwd, env):
    return subprocess.run(args, cwd=cwd, env=env, check=True, capture_output=True,
                          text=True, timeout=90).stdout


@pytest.fixture
def distribution(tmp_path):
    """Export tracked distribution files from the working tree, not local state."""
    checkout = tmp_path / "distribution"
    checkout.mkdir()
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", ".claude-plugin", ".cursor-plugin",
         ".github/plugin", "skills", "plugins", "package.json", "README.md"], cwd=ROOT,
    ).decode().split("\0")
    for name in filter(None, names):
        source = ROOT / name
        if source.is_file():
            target = checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return checkout


def test_claude_accepts_marketplace(distribution, tmp_path):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(tmp_path / "claude"))

    run(["claude", "plugin", "validate", str(distribution)], cwd=tmp_path, env=env)


def test_claude_installs_standalone_hook_plugin(distribution, tmp_path):
    config = tmp_path / "claude"
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(config))
    run(["claude", "plugin", "marketplace", "add", str(distribution)],
        cwd=tmp_path, env=env)
    run(["claude", "plugin", "install", "self-improve@killallgit"],
        cwd=tmp_path, env=env)
    registry = json.loads((config / "plugins/installed_plugins.json").read_text())
    installed = Path(registry["plugins"]["self-improve@killallgit"][0]["installPath"])
    assert (installed / "hooks/hooks.json").is_file()
    assert run(["sh", str(installed / "scripts/improve.sh")],
               cwd=tmp_path, env=env) == "[IMPROVE]: hook ok\n"


@pytest.mark.parametrize(("plugin", "skill_names"), [
    ("killall-skills", [
        "architectural-review", "catch-up", "clean-tree", "git-janitor",
        "independent-review", "kustomize", "lets-finish", "wait-for-action",
    ]),
    ("independent-review", ["independent-review"]),
])
def test_codex_installs_only_declared_skill_paths(distribution, tmp_path, plugin, skill_names):
    home = tmp_path / "codex"
    home.mkdir()
    env = dict(os.environ, CODEX_HOME=str(home))
    run(["codex", "plugin", "marketplace", "add", str(distribution), "--json"],
        cwd=tmp_path, env=env)

    result = json.loads(run(
        ["codex", "plugin", "add", f"{plugin}@killallgit", "--json"],
        cwd=tmp_path, env=env,
    ))

    installed = Path(result["installedPath"])
    manifest = json.loads((installed / ".codex-plugin/plugin.json").read_text())
    catalog = json.loads((distribution / ".claude-plugin/marketplace.json").read_text())
    expected = next(entry for entry in catalog["plugins"] if entry["name"] == plugin)
    assert result["pluginId"] == f"{plugin}@killallgit"
    assert manifest["skills"] == expected["skills"] == [
        f"./skills/{name}" for name in skill_names
    ]
    assert all((installed / path / "SKILL.md").is_file() for path in manifest["skills"])
    assert not (installed / ".beads").exists()
    assert not (installed / "tmp").exists()


def test_codex_installs_standalone_hook_plugin(distribution, tmp_path):
    home = tmp_path / "codex"
    home.mkdir()
    env = dict(os.environ, CODEX_HOME=str(home))
    run(["codex", "plugin", "marketplace", "add", str(distribution), "--json"],
        cwd=tmp_path, env=env)
    result = json.loads(run(
        ["codex", "plugin", "add", "self-improve@killallgit", "--json"],
        cwd=tmp_path, env=env,
    ))
    installed = Path(result["installedPath"])
    manifest = json.loads((installed / ".codex-plugin/plugin.json").read_text())
    assert manifest["name"] == "self-improve"
    assert not manifest.get("skills")
    hooks = json.loads((installed / "hooks/hooks.json").read_text())["hooks"]
    command = hooks["Stop"][0]["hooks"][0]["command"]
    output = run(["sh", "-c", command], cwd=tmp_path,
                 env={**env, "CLAUDE_PLUGIN_ROOT": str(installed)})
    assert output == "[IMPROVE]: hook ok\n"
