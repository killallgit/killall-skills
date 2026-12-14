"""Exercise Pi package installation and its TypeScript callback without a model."""
import json
import os
from pathlib import Path
import subprocess

import pytest

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def test_pi_installs_package(tmp_path):
    agent_dir = tmp_path / "agent"
    env = {**os.environ, "PI_CODING_AGENT_DIR": str(agent_dir)}
    subprocess.run(
        ["pi", "install", str(ROOT / "plugins/self-improve")],
        cwd=tmp_path, env=env, check=True, capture_output=True, text=True, timeout=90,
    )
    settings = json.loads((agent_dir / "settings.json").read_text())
    assert [str((agent_dir / source).resolve()) for source in settings["packages"]] == [
        str(ROOT / "plugins/self-improve")
    ]


def test_pi_settled_callback_runs_script_and_skips_aborts(tmp_path):
    extension = (ROOT / "plugins/self-improve/extensions/index.ts").as_uri()
    script = """
import assert from 'node:assert/strict';
import { promisify } from 'node:util';
import { execFile } from 'node:child_process';
const { default: extension } = await import(process.argv[1]);
const handlers = new Map();
let calls = 0;
const output = [];
extension({
  on(event, handler) { handlers.set(event, handler); },
  async exec(command, args, options) {
    calls++;
    const result = await promisify(execFile)(command, args, options);
    return { ...result, code: 0 };
  },
});
assert.deepEqual([...handlers.keys()], ['agent_settled']);
const ctx = { cwd: process.cwd(), hasUI: true,
  ui: { notify(text, level) { output.push([text, level]); } } };
const handler = handlers.get('agent_settled');
await handler({ aborted: true }, ctx);
assert.equal(calls, 0);
await handler({ aborted: false }, ctx);
assert.equal(calls, 1);
assert.deepEqual(output, [['[IMPROVE]: hook ok', 'info']]);
await handler({ aborted: false }, { ...ctx, hasUI: false });
assert.equal(calls, 2);
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script, extension],
        cwd=tmp_path, check=True, capture_output=True, text=True, timeout=30,
    )
    assert result.stdout == ""
    assert result.stderr == "[IMPROVE]: hook ok\n"
