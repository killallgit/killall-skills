"""Regression contracts for advisory authority, approval, and scope boundaries."""
from pathlib import Path
import tomllib

import pytest


ROOT = Path(__file__).resolve().parents[1] / "agent-definitions"


def body(host, role):
    path = ROOT / host / f"engineering-{role}"
    if host == "codex":
        return tomllib.loads(path.with_suffix(".toml").read_text())["developer_instructions"]
    return path.with_suffix(".md").read_text().split("---", 2)[2]


@pytest.mark.parametrize("host", ["claude", "codex", "pi"])
def test_optimization_architect_remains_advisory(host):
    prompt = body(host, "autonomous-optimization-architect")
    assert "This role produces designs and reviews, not live experiments or production changes." in prompt
    assert "explicit authorization for the dataset, destination providers, budget, and retention policy" in prompt
    assert "separate deployment approval" in prompt
    metadata = (ROOT / host / ("engineering-autonomous-optimization-architect" + (".toml" if host == "codex" else ".md"))).read_text()
    assert "Advisory architect who designs and reviews bounded API shadow evaluations" in metadata
    assert "continuously shadow-tests APIs" not in metadata
    for unsafe in (
        "Run experimental AI models on real user data in the background",
        "autonomously update the router weights",
        "I have updated the router weights",
        "entirely autonomously",
    ):
        assert unsafe not in prompt


@pytest.mark.parametrize("host", ["claude", "codex", "pi"])
def test_blocking_approval_fails_closed(host):
    prompt = body(host, "multi-agent-systems-architect")
    assert "On timeout, keep the action blocked and reject or escalate" in prompt
    assert "default approve" not in prompt


@pytest.mark.parametrize("host", ["claude", "codex", "pi"])
def test_senior_developer_enhancements_follow_scope(host):
    prompt = body(host, "senior-developer")
    assert "Implement theme controls only when required by the specification" in prompt
    assert "Add motion and visual effects only when requested" in prompt
    assert "Completion requires the agreed scope, not extra visual enhancements" in prompt
    for unsafe in (
        "theme toggle on every site",
        "Implement sophisticated animations and transitions",
        "Push beyond basic functionality to premium feel",
    ):
        assert unsafe not in prompt


@pytest.mark.parametrize("host", ["claude", "codex", "pi"])
def test_dead_code_removal_requires_more_than_tests(host):
    prompt = body(host, "minimal-change-engineer")
    assert "Check static references, dynamic loading, public contracts, and platform-specific callers" in prompt
    assert "Passing tests are supporting evidence, not proof that code is unused" in prompt
    assert "Either it's needed (revert) or it's not (commit)" not in prompt
