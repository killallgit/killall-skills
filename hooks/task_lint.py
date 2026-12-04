#!/usr/bin/env python3
"""PostToolUse hook: run `task lint -- <filepath>` on edited files when available."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import TextIO

PATCH_FILE_RE = re.compile(r"^\*\*\* (?:(?:Add|Update) File|Move to): (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class LintFailure:
    path: Path
    returncode: int
    output: str


def parse_patch_paths(patch_text: str) -> list[str]:
    return [match.group(1).strip() for match in PATCH_FILE_RE.finditer(patch_text)]


def extract_edited_paths(payload: object, fallback_cwd: Path | None = None) -> list[Path]:
    if not isinstance(payload, dict):
        return []

    cwd_value = payload.get("cwd")
    base_dir = Path(cwd_value) if isinstance(cwd_value, str) and cwd_value else (fallback_cwd or Path.cwd())

    raw_paths: list[str] = []
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        file_path = tool_input.get("file_path")
        if isinstance(file_path, str) and file_path:
            raw_paths.append(file_path)

        command = tool_input.get("command")
        if (
            isinstance(command, str)
            and command
            and (payload.get("tool_name") == "apply_patch" or "*** Begin Patch" in command)
        ):
            raw_paths.extend(parse_patch_paths(command))

    top_level_path = payload.get("file_path")
    if isinstance(top_level_path, str) and top_level_path:
        raw_paths.append(top_level_path)

    return _resolve_unique_paths(raw_paths, base_dir)


def _resolve_unique_paths(raw_paths: Sequence[str], base_dir: Path) -> list[Path]:
    seen: set[Path] = set()
    resolved: list[Path] = []
    for raw in raw_paths:
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = base_dir / candidate
        normalized = Path(os.path.abspath(candidate))
        if normalized not in seen:
            seen.add(normalized)
            resolved.append(normalized)
    return resolved


def has_lint_task(directory: Path, task_bin: str) -> bool:
    try:
        result = subprocess.run(
            [task_bin, "--summary", "--disable-fuzzy", "lint"],
            cwd=directory,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return False
    return result.returncode == 0


def lint_file(path: Path, task_bin: str) -> LintFailure | None:
    try:
        result = subprocess.run(
            [task_bin, "lint", "--", str(path)],
            cwd=path.parent,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except OSError:
        return None
    if result.returncode == 0:
        return None
    return LintFailure(
        path=path,
        returncode=result.returncode,
        output=(result.stdout or "").strip(),
    )


def run_hook(
    paths: Sequence[Path],
    *,
    task_bin: str | None = None,
    check_task: Callable[[Path, str], bool] = has_lint_task,
    run_lint: Callable[[Path, str], LintFailure | None] = lint_file,
) -> list[LintFailure]:
    resolved_task = task_bin if task_bin is not None else shutil.which("task")
    if not resolved_task:
        return []

    available: dict[Path, bool] = {}
    failures: list[LintFailure] = []
    for path in paths:
        if not path.is_file():
            continue
        parent = path.parent
        if parent not in available:
            available[parent] = check_task(parent, resolved_task)
        if not available[parent]:
            continue
        failure = run_lint(path, resolved_task)
        if failure is not None:
            failures.append(failure)
    return failures


def format_failures(failures: Sequence[LintFailure]) -> str:
    blocks = []
    for failure in failures:
        if failure.output:
            blocks.append(f"task lint failed for {failure.path}:\n{failure.output}")
        else:
            blocks.append(f"task lint failed for {failure.path} (exit {failure.returncode})")
    return "\n\n".join(blocks)


def main(argv: Sequence[str] | None = None, stdin: TextIO | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        paths = _resolve_unique_paths(args, Path.cwd())
    else:
        stream = sys.stdin if stdin is None else stdin
        raw = stream.read().strip()
        if not raw:
            return 0
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return 0
        paths = extract_edited_paths(payload)

    failures = run_hook(paths)
    if not failures:
        return 0

    print(format_failures(failures), file=sys.stderr)
    # Exit code 2 surfaces stderr back to Claude Code and Codex as PostToolUse feedback.
    return 2


if __name__ == "__main__":
    sys.exit(main())
