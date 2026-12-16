"""The manual review is a portable skill, never an automatic hook."""
import json
from pathlib import Path

import yaml

from generate_manifests import parse_skill


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/self-improve"


def test_self_improve_requires_explicit_invocation():
    skill = parse_skill((SKILL / "SKILL.md").read_text())
    assert skill.name == "self-improve"
    assert skill.user_only
    policy = yaml.safe_load((SKILL / "agents/openai.yaml").read_text())
    assert policy["policy"]["allow_implicit_invocation"] is False


def test_self_improve_has_no_automatic_plugin_wiring():
    assert not (ROOT / "plugins/self-improve").exists()
    config = json.loads((ROOT / "scripts/marketplace.config.json").read_text())
    assert all(plugin["name"] != "self-improve" for plugin in config.get("plugins", []))
    package = json.loads((ROOT / "package.json").read_text())
    assert not package.get("pi", {}).get("extensions")


def test_self_improve_is_distributed_as_a_skill_not_a_hook():
    for relative in (".claude-plugin/marketplace.json", ".github/plugin/marketplace.json"):
        catalog = json.loads((ROOT / relative).read_text())
        single = next(plugin for plugin in catalog["plugins"] if plugin["name"] == "self-improve")
        bundle = next(plugin for plugin in catalog["plugins"] if plugin["name"] == "killall-skills")
        assert single["skills"] == ["./skills/self-improve"]
        assert "./skills/self-improve" in bundle["skills"]
        assert "hooks" not in single
