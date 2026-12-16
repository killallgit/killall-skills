"""Execute the repo-owned callback, not React or browser keyboard behavior."""
from pathlib import Path
import re
import subprocess

import pytest


pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def test_action_passes_row_once_and_optional_callback_is_safe():
    body = (ROOT / "agent-definitions/claude/engineering-frontend-developer.md").read_text()
    snippet = re.search(r"```tsx\n(.*?)```", body, re.S)[1]
    handler = re.search(r"const handleRowClick = useCallback\(\(row: any\) => \{(.*?)\n  \},", snippet, re.S)[1]
    click = re.search(r"onClick=\{\(\) => (.*?)\}", snippet)[1]
    script = f"""
const assert = require('node:assert/strict');
const row = {{id: 7}};
const calls = [];
let onRowClick = value => calls.push(value);
const handleRowClick = row => {{{handler}}};
const click = () => {click};
click();
assert.deepEqual(calls, [row]);
onRowClick = undefined;
click();
assert.deepEqual(calls, [row]);
"""
    subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True, timeout=30)
