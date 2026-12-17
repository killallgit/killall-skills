"""Offline contracts for the repo-owned frontend recipe, not React/browser tests."""
from pathlib import Path
import re
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1] / "agent-definitions"


def bodies():
    name = "engineering-frontend-developer"
    return [
        (ROOT / host / f"{name}.md").read_text().split("---", 2)[2].strip()
        for host in ("claude", "pi")
    ] + [tomllib.loads((ROOT / "codex" / f"{name}.toml").read_text())["developer_instructions"].strip()]


class FrontendRecipeTests(unittest.TestCase):
    def test_bodies_match(self):
        claude, pi, codex = bodies()
        self.assertEqual(claude, pi)
        self.assertEqual(claude, codex)

    def test_native_action_is_conditional_and_rows_do_not_handle_events(self):
        snippet = re.search(r"```tsx\n(.*?)```", bodies()[0], re.S)[1]
        row = re.search(r"<div\s+key=\{virtualItem.key\}(.*?)\n            >", snippet, re.S)[1]
        self.assertIn('role="row"', row)
        self.assertNotRegex(row, r"tabIndex|onClick|onKeyDown|onKeyUp")
        action = re.search(r"\{onRowClick && \((.*?)\n\s*\)\}", snippet, re.S)[1]
        self.assertIn('role="cell"', action)
        button = re.search(r"<button\s+(.*?)\n(.*?)</button>", action, re.S)
        self.assertIn('type="button"', button[1])
        self.assertTrue(button[2].strip())  # Accessible name from visible text.
        self.assertNotRegex(button[1], r"role=|tabIndex|onKeyDown|onKeyUp")
        # Native button owns Enter/Space activation; no ancestor click means no
        # duplicate row action from bubbling, including clicks on other cells.
        self.assertEqual(snippet.count("onClick="), 1)
        self.assertEqual(snippet.count("<button"), 1)


if __name__ == "__main__":
    unittest.main()
