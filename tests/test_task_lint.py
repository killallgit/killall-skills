import io
import json
import os
from pathlib import Path
import subprocess

import pytest

import task_lint


def test_extracts_claude_edit_and_write_file_path(tmp_path):
    target = tmp_path / "src" / "app.py"
    payload = {
        "cwd": str(tmp_path),
        "tool_name": "Edit",
        "tool_input": {"file_path": str(target)},
    }

    paths = task_lint.extract_edited_paths(payload)

    assert paths == [target]


def test_extracts_codex_apply_patch_paths_and_ignores_deletions(tmp_path):
    patch = (
        "*** Begin Patch\n"
        "*** Add File: src/new.py\n"
        "+print('hi')\n"
        "*** Update File: src/old.py\n"
        "*** Move to: src/renamed.py\n"
        "@@\n"
        "-a = 1\n"
        "+a = 2\n"
        "*** Delete File: src/gone.py\n"
        "*** End Patch\n"
    )
    payload = {
        "cwd": str(tmp_path),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    }

    paths = task_lint.extract_edited_paths(payload)

    assert paths == [
        tmp_path / "src" / "new.py",
        tmp_path / "src" / "old.py",
        tmp_path / "src" / "renamed.py",
    ]


def test_extracts_top_level_file_path_and_deduplicates(tmp_path):
    target = tmp_path / "main.go"
    payload = {
        "cwd": str(tmp_path),
        "tool_input": {"file_path": "main.go"},
        "file_path": str(target),
    }

    paths = task_lint.extract_edited_paths(payload)

    assert paths == [target]


def test_ignores_non_patch_bash_commands(tmp_path):
    payload = {
        "cwd": str(tmp_path),
        "tool_name": "Bash",
        "tool_input": {"command": "echo hello"},
    }

    assert task_lint.extract_edited_paths(payload) == []


def test_run_hook_skips_silently_when_task_binary_is_missing(tmp_path, monkeypatch):
    edited = tmp_path / "app.py"
    edited.write_text("x = 1\n")
    monkeypatch.setattr(task_lint.shutil, "which", lambda _name: None)

    failures = task_lint.run_hook([edited])

    assert failures == []


def test_run_hook_skips_deleted_and_missing_files(tmp_path):
    called = []
    missing = tmp_path / "deleted.py"

    failures = task_lint.run_hook(
        [missing],
        task_bin="/usr/bin/task",
        check_task=lambda directory, task_bin: called.append(directory) or True,
        run_lint=lambda path, task_bin: called.append(path) or None,
    )

    assert failures == []
    assert called == []


def test_run_hook_skips_silently_when_lint_task_is_absent(tmp_path):
    edited = tmp_path / "app.py"
    edited.write_text("x = 1\n")
    lint_calls = []

    failures = task_lint.run_hook(
        [edited],
        task_bin="/usr/bin/task",
        check_task=lambda _directory, _task_bin: False,
        run_lint=lambda path, _task_bin: lint_calls.append(path) or None,
    )

    assert failures == []
    assert lint_calls == []


def test_run_hook_caches_task_lookup_per_directory_and_collects_all_failures(tmp_path):
    first = tmp_path / "a.py"
    second = tmp_path / "b.py"
    first.write_text("a = 1\n")
    second.write_text("b = 2\n")
    checks = []

    def check_task(directory, _task_bin):
        checks.append(directory)
        return True

    def run_lint(path, _task_bin):
        return task_lint.LintFailure(path=path, returncode=1, output=f"bad {path.name}")

    failures = task_lint.run_hook(
        [first, second],
        task_bin="/usr/bin/task",
        check_task=check_task,
        run_lint=run_lint,
    )

    assert checks == [tmp_path]
    assert [failure.path for failure in failures] == [first, second]


def test_main_exits_silently_on_empty_or_invalid_json(capsys):
    assert task_lint.main([], stdin=io.StringIO("")) == 0
    assert task_lint.main([], stdin=io.StringIO("{not json")) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_main_exits_2_with_linter_output_on_stderr_when_lint_fails(tmp_path, monkeypatch, capsys):
    edited = tmp_path / "bad.py"
    edited.write_text("x = 1\n")
    monkeypatch.setattr(
        task_lint,
        "run_hook",
        lambda paths: [task_lint.LintFailure(path=paths[0], returncode=1, output="E001 unused")],
    )
    payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(edited)}})

    rc = task_lint.main([], stdin=io.StringIO(payload))

    assert rc == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "E001 unused" in captured.err
    assert str(edited) in captured.err


def write_fake_task(bin_dir: Path, body: str) -> None:
    script = bin_dir / "task"
    script.write_text(f"#!/usr/bin/env bash\nset -euo pipefail\n{body}\n")
    script.chmod(0o755)


def run_script(payload: dict, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    script = Path(__file__).resolve().parents[1] / "hooks" / "task_lint.py"
    return subprocess.run(
        ["python3", str(script)],
        input=json.dumps(payload),
        env=env,
        capture_output=True,
        text=True,
    )


def test_cli_runs_task_lint_with_filepath_and_stays_silent_on_success(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "invocations.log"
    write_fake_task(
        bin_dir,
        f"""
if [[ "${{1:-}}" == "--summary" ]]; then
    [[ "${{2:-}}" == "--disable-fuzzy" && "${{3:-}}" == "lint" ]]
    exit $?
fi
printf '%s\\n' "$*" >> {json.dumps(str(log))}
echo "all good"
""",
    )
    edited = tmp_path / "project" / "sub" / "file with spaces.py"
    edited.parent.mkdir(parents=True)
    edited.write_text("x = 1\n")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    result = run_script(
        {"cwd": str(tmp_path / "project"), "tool_name": "Write", "tool_input": {"file_path": str(edited)}},
        env,
    )

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
    assert log.read_text().strip() == f"lint -- {edited}"


def test_cli_surfaces_stdout_and_stderr_and_exits_2_on_lint_failure(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_fake_task(
        bin_dir,
        """
if [[ "${1:-}" == "--summary" ]]; then
    exit 0
fi
echo "src/bad.py:1:1: F401 unused import"
echo "task: Failed to run task lint" >&2
exit 1
""",
    )
    edited = tmp_path / "src" / "bad.py"
    edited.parent.mkdir(parents=True)
    edited.write_text("import os\n")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    result = run_script(
        {"cwd": str(tmp_path), "tool_name": "Edit", "tool_input": {"file_path": str(edited)}},
        env,
    )

    assert result.returncode == 2
    assert result.stdout == ""
    assert "F401 unused import" in result.stderr
    assert "Failed to run task lint" in result.stderr


def test_cli_exits_0_silently_when_task_reports_no_lint_task(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_fake_task(
        bin_dir,
        """
if [[ "${1:-}" == "--summary" ]]; then
    echo 'task: Task "lint" does not exist' >&2
    exit 200
fi
echo "should never run" >&2
exit 99
""",
    )
    edited = tmp_path / "app.py"
    edited.write_text("x = 1\n")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    result = run_script(
        {"cwd": str(tmp_path), "tool_name": "Edit", "tool_input": {"file_path": str(edited)}},
        env,
    )

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""


def test_cli_lints_codex_apply_patch_moved_file_and_skips_removed_paths(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "invocations.log"
    write_fake_task(
        bin_dir,
        f"""
if [[ "${{1:-}}" == "--summary" ]]; then
    exit 0
fi
printf '%s\\n' "$*" >> {json.dumps(str(log))}
""",
    )
    renamed = tmp_path / "src" / "renamed.py"
    renamed.parent.mkdir(parents=True)
    renamed.write_text("x = 2\n")
    patch = (
        "*** Begin Patch\n"
        "*** Update File: src/old.py\n"
        "*** Move to: src/renamed.py\n"
        "*** Delete File: src/gone.py\n"
        "*** End Patch\n"
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    result = run_script(
        {"cwd": str(tmp_path), "tool_name": "apply_patch", "tool_input": {"command": patch}},
        env,
    )

    assert result.returncode == 0
    assert log.read_text().strip() == f"lint -- {renamed}"


def test_cli_reports_exit_code_when_failing_lint_produces_no_output(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_fake_task(
        bin_dir,
        """
if [[ "${1:-}" == "--summary" ]]; then
    exit 0
fi
exit 3
""",
    )
    edited = tmp_path / "app.py"
    edited.write_text("x = 1\n")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}

    result = run_script(
        {"cwd": str(tmp_path), "tool_name": "Edit", "tool_input": {"file_path": str(edited)}},
        env,
    )

    assert result.returncode == 2
    assert result.stdout == ""
    assert "(exit 3)" in result.stderr
