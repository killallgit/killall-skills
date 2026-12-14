"""Model-free smoke tests for the shared completion script and hook contract."""
import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/self-improve"


def test_hook_runs_packaged_script_from_unrelated_directory(tmp_path):
    installed = tmp_path / "plugin with spaces"
    shutil.copytree(PLUGIN, installed)
    hooks = json.loads((installed / "hooks/hooks.json").read_text())["hooks"]
    assert list(hooks) == ["Stop"]
    command = hooks["Stop"][0]["hooks"][0]
    assert command["type"] == "command"
    result = subprocess.run(
        ["sh", "-c", command["command"]],
        input='{"hook_event_name":"Stop"}', capture_output=True, text=True,
        cwd=tmp_path, env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(installed)},
        check=True, timeout=10,
    )
    assert result.stdout == "[IMPROVE]: hook ok\n"
    assert result.stderr == ""
    for host in ("claude", "codex"):
        manifest = json.loads((installed / f".{host}-plugin/plugin.json").read_text())
        assert manifest["name"] == "self-improve"
        assert "skills" not in manifest


def test_pi_packages_declare_only_self_improve_extension():
    for root in (ROOT, PLUGIN):
        manifest = json.loads((root / "package.json").read_text())
        assert list(manifest["pi"]) == ["extensions"]
        entries = manifest["pi"]["extensions"]
        assert len(entries) == 1
        assert (root / entries[0]).resolve() == PLUGIN / "extensions/index.ts"
