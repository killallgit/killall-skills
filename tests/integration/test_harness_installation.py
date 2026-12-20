"""Distribution checks against real CLIs; no model calls or account credentials."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def run(args, *, cwd, env, input=None):
    return subprocess.run(args, cwd=cwd, env=env, input=input, check=True, capture_output=True,
                          text=True, timeout=90).stdout


@pytest.fixture
def distribution(tmp_path):
    """Export the entire tracked repository so reserved plugin roots stay visible."""
    checkout = tmp_path / "distribution"
    checkout.mkdir()
    names = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=ROOT,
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


def test_claude_installs_manual_self_improve_skill(distribution, tmp_path):
    config = tmp_path / "claude"
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(config), HOME=str(tmp_path),
               ANTHROPIC_API_KEY="test-key-not-used")
    for variable in ("ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                     "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"):
        env.pop(variable, None)
    run(["claude", "plugin", "marketplace", "add", str(distribution)],
        cwd=tmp_path, env=env)
    run(["claude", "plugin", "install", "self-improve@killallgit"],
        cwd=tmp_path, env=env)
    registry = json.loads((config / "plugins/installed_plugins.json").read_text())
    installed = Path(registry["plugins"]["self-improve@killallgit"][0]["installPath"])
    skill = installed / "skills/self-improve/SKILL.md"
    assert skill.is_file()
    frontmatter = yaml.safe_load(skill.read_text().split("---", 2)[1])
    assert frontmatter["disable-model-invocation"] is True
    assert not (installed / "hooks/hooks.json").exists()
    assert not (installed / "plugins/self-improve").exists()
    assert (installed / "agent-definitions/claude/engineering-code-reviewer.md").is_file()
    assert (installed / "agent-definitions/LICENSE").is_file()
    # Initialize the complete installed plugin without any prompt/model request.
    request = {"type": "control_request", "request_id": "init",
               "request": {"subtype": "initialize"}}
    output = run(
        ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json",
         "--verbose", "--setting-sources", "user", "--strict-mcp-config",
         "--mcp-config", '{"mcpServers":{}}'],
        cwd=tmp_path, env=env, input=json.dumps(request) + "\n",
    )
    responses = [json.loads(line) for line in output.splitlines() if line.strip()]
    initialized = next(event["response"] for event in responses
                       if event.get("type") == "control_response"
                       and event["response"].get("request_id") == "init")
    assert initialized["subtype"] == "success"
    assert not [agent for agent in initialized["response"]["agents"]
                if agent["name"].startswith("self-improve:")]


@pytest.mark.parametrize(("plugin", "skill_names"), [
    ("killall-skills", [
        "architectural-review", "catch-up", "clean-tree", "git-janitor",
        "independent-review", "kustomize", "lets-finish", "logseq", "rust-app",
        "self-improve", "source-attribution", "wait-for-action",
    ]),
    ("independent-review", ["independent-review"]),
    ("self-improve", ["self-improve"]),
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
    if "self-improve" in skill_names:
        policy = yaml.safe_load((installed / "skills/self-improve/agents/openai.yaml").read_text())
        assert policy["policy"]["allow_implicit_invocation"] is False
        assert not (installed / "hooks/hooks.json").exists()
