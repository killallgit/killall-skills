"""Generation must preserve host policies and make edited copies detectable."""
from pathlib import Path
import subprocess
import sys
import tomllib

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from generate_agents import main, render_agent


ROOT = Path(__file__).resolve().parents[1]
SOURCE = """---
name: Example Architect
model: opus
effort: high
tools: Read, Grep, Glob, Bash, WebFetch, WebSearch
description: 'Review APIs: quotes, Unicode 🏗️, and paths.'
---

# Example

Keep \"quoted\" text, backslashes \\ and TOML delimiters ''' intact.
"""


def parse_markdown(text):
    _, frontmatter, body = text.split("---", 2)
    return yaml.safe_load(frontmatter), body.strip()


def test_render_preserves_shared_fields_and_read_only_host_policy():
    outputs = render_agent(SOURCE)
    original, body = parse_markdown(SOURCE)
    pi, pi_body = parse_markdown(outputs["pi"])
    codex = tomllib.loads(outputs["codex"])
    assert pi_body == codex.pop("developer_instructions") == body
    assert pi == {
        "name": original["name"], "description": original["description"],
        "tools": ["read", "grep", "find", "bash"],
    }
    assert codex == {
        "name": original["name"], "description": original["description"],
        "model": "gpt-6-astra", "model_reasoning_effort": "high",
        "sandbox_mode": "read-only",
    }


def test_editing_policy_and_tool_order_are_preserved():
    text = SOURCE.replace("model: opus", "model: sonnet").replace("effort: high", "effort: low")
    text = text.replace("Read, Grep, Glob, Bash, WebFetch, WebSearch", "Read, Grep, Glob, Edit, Write")
    outputs = render_agent(text)
    pi, _ = parse_markdown(outputs["pi"])
    codex = tomllib.loads(outputs["codex"])
    assert pi["tools"] == ["read", "grep", "find", "edit", "write"]
    assert codex["model"] == "gpt-6.1-sol"
    assert codex["model_reasoning_effort"] == "low"
    assert "sandbox_mode" not in codex


@pytest.mark.parametrize("old,new", [
    ("model: opus", "model: unknown"),
    ("effort: high", "effort: unknown"),
    ("Read, Grep", "Unknown, Grep"),
    ("name: Example Architect", "name: ''"),
])
def test_invalid_source_is_rejected(old, new):
    text = SOURCE.replace(old, new)
    with pytest.raises(ValueError):
        render_agent(text)


def test_empty_body_is_rejected():
    text = SOURCE[:SOURCE.index("# Example")]
    with pytest.raises(ValueError):
        render_agent(text)


def test_generate_check_and_stale_outputs(tmp_path, capsys):
    source = tmp_path / "agent-definitions/claude/example.md"
    source.parent.mkdir(parents=True)
    source.write_text(SOURCE)
    assert main(["--check"], root=tmp_path) == 1
    assert not (tmp_path / "agent-definitions/codex").exists()
    assert main([], root=tmp_path) == 0
    generated = tmp_path / "agent-definitions/codex/example.toml"
    before = generated.read_bytes()
    assert main([], root=tmp_path) == 0
    assert generated.read_bytes() == before
    assert main(["--check"], root=tmp_path) == 0
    generated.write_text(generated.read_text() + "# drift\n")
    assert main(["--check"], root=tmp_path) == 1
    assert generated.read_text().endswith("# drift\n")
    assert main([], root=tmp_path) == 0
    stale = generated.with_name("removed.toml")
    stale.write_text("# stale\n")
    assert main(["--check"], root=tmp_path) == 1
    assert main([], root=tmp_path) == 1
    assert stale.read_text() == "# stale\n"
    assert "removed.toml" in capsys.readouterr().out


@pytest.mark.parametrize("invalid", [
    SOURCE.replace("model: opus", "model: unknown"),
    "---\nname: [\n---\nbody\n",
])
def test_invalid_roster_leaves_existing_outputs_untouched(tmp_path, invalid):
    sources = tmp_path / "agent-definitions/claude"
    sources.mkdir(parents=True)
    first = sources / "a-valid.md"
    first.write_text(SOURCE)
    assert main([], root=tmp_path) == 0
    generated = [
        tmp_path / "agent-definitions" / host / ("a-valid" + extension)
        for host, extension in (("codex", ".toml"), ("pi", ".md"))
    ]
    before = {path: path.read_bytes() for path in generated}
    first.write_text(SOURCE.replace("# Example", "# Changed"))
    (sources / "z-invalid.md").write_text(invalid)
    assert main([], root=tmp_path) == 1
    assert {path: path.read_bytes() for path in generated} == before
    assert sorted(path.name for path in generated[0].parent.iterdir()) == ["a-valid.toml"]
    assert sorted(path.name for path in generated[1].parent.iterdir()) == ["a-valid.md"]


def test_empty_roster_is_rejected_without_writing(tmp_path):
    assert main([], root=tmp_path) == 1
    assert list(tmp_path.iterdir()) == []


def test_checked_in_outputs_are_current():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/generate_agents.py"), "--check"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
