#!/usr/bin/env python3
"""Opt-in coding-agent launcher; leaves the target cwd and configuration untouched.

Usage: uv run --no-project --no-python-downloads --no-sync /path/scripts/coding-agent.py --agent claude|codex 'task'

Every invocation reads templates/AGENTS.md and templates/coder.md from this
checkout. Claude receives them via --append-system-prompt and the task as a
positional argument. Codex receives the templates and task together as its
positional initial prompt (codex -- <prompt>), without overriding configured
developer_instructions. Both retain native project instruction loading.

--print-context prints the injected templates without launching a model.
No hooks, configuration installs, or performance/compliance guarantees.
"""

import argparse
from pathlib import Path
import subprocess
import sys


def read_template(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    begin = f"<!-- BEGIN KILLALL {name} -->"
    end = f"<!-- END KILLALL {name} -->"
    if (
        text.count(begin) != 1
        or text.count(end) != 1
        or not text.strip().startswith(begin)
        or not text.strip().endswith(end)
        or not text[text.index(begin) + len(begin):text.index(end)].strip()
    ):
        raise ValueError(f"Invalid template markers or empty content: {path}")
    return text


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agent", required=True, choices=("claude", "codex"))
    parser.add_argument("--print-context", action="store_true", help="print templates; do not launch")
    parser.add_argument("task", help="task to send as one argument")
    args = parser.parse_args(argv)
    if not args.task.strip():
        parser.error("task must not be empty")

    templates = Path(__file__).resolve().parents[1] / "templates"
    try:
        canonical = read_template(templates / "AGENTS.md", "AGENTS.md")
        workflow = read_template(templates / "coder.md", "coder.md")
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))
    context = canonical + "\n\n" + workflow
    if args.print_context:
        print(context, end="")
        return 0

    if args.agent == "claude":
        command = ["claude", "--append-system-prompt", context, "--", "# Task\n\n" + args.task]
    else:
        command = ["codex", "--", context + "\n\n# Task\n\n" + args.task]
    try:
        status = subprocess.run(command).returncode
    except FileNotFoundError as error:
        print(f"Cannot launch {args.agent}: {error}", file=sys.stderr)
        return 127
    except OSError as error:
        print(f"Cannot launch {args.agent}: {error}", file=sys.stderr)
        return 126
    return status if status >= 0 else 128 - status


if __name__ == "__main__":
    sys.exit(main())
