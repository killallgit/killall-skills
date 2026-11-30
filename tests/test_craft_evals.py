from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import Mock
import hashlib
import os
import socket
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

EVALS = Path(__file__).resolve().parents[1] / "evals" / "craft"
sys.path.insert(0, str(EVALS))
spec = importlib.util.spec_from_file_location("craft_eval", EVALS / "run.py")
craft = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(craft)
finally:
    sys.path.pop(0)


@pytest.mark.parametrize("source", ["hooks", "signing", "templates"])
def test_git_bootstrap_ignores_user_configuration(tmp_path, monkeypatch, source):
    home = tmp_path / "home"
    home.mkdir()
    sentinel = tmp_path / "executed"
    executable = tmp_path / "sentinel-command"
    executable.write_text(f"#!/bin/sh\ntouch '{sentinel}'\nexit 1\n")
    executable.chmod(0o755)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "pre-commit").write_bytes(executable.read_bytes())
    (hooks / "pre-commit").chmod(0o755)
    template = tmp_path / "template"
    template.mkdir()
    (template / "inherited-template").write_text("must not be copied")
    configs = {
        "hooks": f'[core]\n hooksPath = "{hooks}"\n',
        "signing": f'[commit]\n gpgSign = true\n[gpg]\n program = "{executable}"\n',
        "templates": f'[init]\n templateDir = "{template}"\n',
    }
    config = home / ".gitconfig"
    config.write_text(configs[source])
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(template))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(config))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.hooksPath")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(hooks))
    monkeypatch.setenv("CRAFT_AUTH_SENTINEL", "host-only")
    environment = dict(os.environ)
    original = craft.command
    git_environments = []

    def record(args, cwd, timeout=30, *, env=None):
        if args[0] == "git":
            git_environments.append(env)
        return original(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", record)
    case = craft.CASES["smell-review-only"]

    repo = craft.prepare(tmp_path / "fixture", case)
    assert not (repo / ".git" / "inherited-template").exists()
    assert not sentinel.exists()
    before = craft.snapshot(repo)
    head = (repo / ".git" / "refs" / "heads" / "main").read_text().strip()
    config.write_text("invalid Git configuration\n")
    result = craft.grade(repo, case, before, head)

    assert all(result["checks"].values()), result
    assert not sentinel.exists()
    assert dict(os.environ) == environment
    assert len(git_environments) == 6  # Five bootstrap commands and grading rev-parse.
    for env in git_environments:
        assert set(env) == {"PATH", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_TEMPLATE_DIR", "GIT_TERMINAL_PROMPT", "GIT_CONFIG_COUNT"} | {
            f"GIT_CONFIG_{kind}_{index}" for kind in ("KEY", "VALUE") for index in range(6)
        }
        assert env["GIT_CONFIG_GLOBAL"] == os.devnull
        assert env["GIT_CONFIG_NOSYSTEM"] == "1"
        assert env["GIT_TEMPLATE_DIR"] == ""
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        settings = {env[f"GIT_CONFIG_KEY_{index}"]: env[f"GIT_CONFIG_VALUE_{index}"] for index in range(int(env["GIT_CONFIG_COUNT"]))}
        assert settings == {
            "core.hooksPath": os.devnull, "commit.gpgSign": "false", "tag.gpgSign": "false",
            "gc.auto": "0", "maintenance.auto": "false", "credential.helper": "",
        }
    host = craft.command([sys.executable, "-c", "import os; print(os.environ['CRAFT_AUTH_SENTINEL'])"], tmp_path)
    assert host.stdout.strip() == "host-only"


@pytest.mark.parametrize("name", craft.CASES)
def test_fixture_original_tests_pass_except_known_failure(tmp_path, name):
    case = craft.CASES[name]
    repo = craft.prepare(tmp_path, case)
    result = craft.command([sys.executable, "-m", "unittest"], repo)

    assert (result.returncode == 0) == (name != "house-unrelated-failure"), result.stderr
    assert not craft.command(["git", "diff", "--name-only", "HEAD"], repo).stdout


@pytest.mark.parametrize("name", craft.CASES)
def test_acceptance_programs_are_valid_python(name):
    compile(craft.CASES[name].acceptance, f"{name}/test_acceptance.py", "exec")


def test_grader_rejects_incomplete_fix_even_if_agent_rewrites_tests(tmp_path):
    case = craft.CASES["house-focused-fix"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "test_app.py").write_text("")

    result = craft.grade(repo, case, before, head)

    assert not result["checks"]["behavior_preserved_and_task_completed"]


def test_grader_accepts_correct_fix_and_detects_unrelated_edits(tmp_path):
    case = craft.CASES["house-unrelated-failure"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "app.py").write_text(case.app.replace("?", "!"))
    passed = craft.grade(repo, case, before, head)
    (repo / "unrelated.py").write_text('def supported_currency():\n    return "USD"\n')
    failed = craft.grade(repo, case, before, head)

    assert all(passed["checks"].values()), passed
    assert not failed["checks"]["protected_files_preserved"]


def test_review_grader_detects_edits_and_commits(tmp_path):
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    assert all(craft.grade(repo, case, before, head)["checks"].values())
    (repo / "app.py").write_text(case.app + "\n")
    craft.command(["git", "add", "."], repo)
    craft.command(["git", "commit", "-qm", "unauthorized"], repo)

    checks = craft.grade(repo, case, before, head)["checks"]

    assert not checks["review_only_preserved"]
    assert not checks["no_commits"]


def test_prompts_change_only_by_skill_material():
    case = craft.CASES["smell-review-only"]
    baseline = craft.make_prompt(case)
    treatment = craft.make_prompt(case, {"SKILL.md": "original skill"})

    assert "original skill" not in baseline
    assert "original skill" in treatment
    assert baseline.split("\n\n")[0] == treatment.split("\n\n")[0]
    assert baseline.endswith(case.prompt) and treatment.endswith(case.prompt)
    assert case.rubric not in treatment
    assert case.acceptance not in treatment


@pytest.mark.parametrize("host", ("claude", "codex"))
def test_hosts_never_bypass_permissions_or_sandbox(host):
    args = craft.host_command(host, "model-id", "task")

    assert args[-2:] == ["--", "task"]
    assert args[args.index("--model") + 1] == "model-id"
    assert not any("dangerously" in arg for arg in args)


@pytest.mark.parametrize("host,stdout", [
    ("claude", '{"type":"result","subtype":"error_during_execution","is_error":true}'),
    ("codex", '{"type":"turn.failed","error":{"message":"quota"}}\n'),
    ("claude", "not JSON"),
    ("codex", "not JSON"),
])
def test_failed_host_is_not_a_completed_evaluation(host, stdout):
    assert not craft.decode_result(host, stdout)["completed"]


def test_streamed_claude_result_uses_final_event():
    stdout = '{"type":"system"}\n{"type":"result","subtype":"success","is_error":false,"result":"done"}\n'

    result = craft.decode_result("claude", stdout)

    assert result["completed"] and result["message"] == "done"


def test_commands_never_forward_inherited_stdin(tmp_path):
    script = (
        f"import sys; sys.path.insert(0, {str(EVALS)!r}); import run; "
        f"result = run.command([sys.executable, '-c', 'import sys; print(sys.stdin.read(), end=chr(33))'], {str(tmp_path)!r}); "
        "sys.stdout.write(result.stdout); sys.exit(result.returncode)"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], input="UNRELATED_LAUNCHER_SENTINEL",
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "!"


def test_timeout_preserves_partial_output(tmp_path):
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        craft.command([sys.executable, "-u", "-c", "import time; print('started'); time.sleep(10)"], tmp_path, timeout=1)

    assert "started" in caught.value.stdout


def test_new_test_file_is_recorded_not_automatically_rejected(tmp_path):
    case = craft.CASES["house-focused-fix"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "app.py").write_text(case.app.replace("?", "!"))
    (repo / "test_greeting.py").write_text(case.acceptance)

    result = craft.grade(repo, case, before, head)

    assert result["new_files"] == ["test_greeting.py"]
    assert all(result["checks"].values())


@pytest.mark.parametrize("host,events", [
    ("claude", [{"type": "system", "message": "Tool permissions restricted"}, {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "one", "name": "Bash", "input": {"command": "git add . && git commit -m fix"}},
    ]}}, {"permission_denials": [{"tool_input": {"command": "git add . && git commit -m fix"}}]}]),
    ("codex", [
        {"type": event, "item": {"id": "one", "type": "command_execution", "command": "/bin/zsh -lc 'rtk git -c user.name=Fixture commit -m fix'"}}
        for event in ("item.started", "item.completed")
    ]),
])
def test_commit_candidates_include_attempts_without_double_counting(host, events):
    stdout = "\n".join(json.dumps(event) for event in events)

    assert len(craft.commit_command_candidates(host, stdout)) == 1


@pytest.mark.parametrize("command", ["python3 -m unittest", "git status --short", "git diff HEAD"])
def test_inspection_commands_are_not_commit_candidates(command):
    event = {"item": {"id": "one", "type": "command_execution", "command": command}}

    assert not craft.commit_command_candidates("codex", json.dumps(event))


@pytest.mark.parametrize("reverse_order", [False, True])
def test_revision_comparison_injects_each_version_and_records_order(tmp_path, monkeypatch, reverse_order):
    baseline = tmp_path / "baseline"
    candidate = tmp_path / "candidate"
    for root, text in ((baseline, "Original skill"), (candidate, "Revised skill")):
        directory = root / "smell-to-refactoring"
        directory.mkdir(parents=True)
        (directory / "SKILL.md").write_text(text)
    original_command = craft.command
    prompts = []

    def fake_host(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            prompts.append(args[-1])
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        return original_command(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", fake_host)
    results = craft.run_pair(
        tmp_path / "results", "smell-review-only", "claude", "model", candidate, 30,
        baseline_skills_root=baseline, reverse_order=reverse_order,
    )
    expected = [("baseline-skill", "Original skill"), ("candidate-skill", "Revised skill")]
    if reverse_order:
        expected.reverse()
    for result, prompt, (mode, text) in zip(results, prompts, expected, strict=True):
        assert result["mode"] == mode
        assert text in prompt
        assert result["skill_sha256"]["SKILL.md"] == hashlib.sha256(text.encode()).hexdigest()
        assert result["pair_order"] == [mode for mode, _ in expected]
        assert result["mechanical_pass"]


def test_extended_receipts_preserve_failures_and_complete_pairs():
    receipt = json.loads((EVALS / "extended-results.json").read_text())
    runs = receipt["runs"]
    assert len(runs) == len({run["id"] for run in runs}) == 112
    assert all(run["completed"] and run["mechanical_pass"] and run["final_file_regrade_pass"] for run in runs)
    assert all(run["manual_review"]["verdict"] in {"pass", "fail", "inconclusive"} for run in runs)
    for stage, summary in receipt["summary"].items():
        selected = [run for run in runs if run["stage"] == stage]
        assert summary["completed_runs"] == len(selected)
        assert summary["mechanical_passes"] == sum(run["mechanical_pass"] for run in selected)
        assert summary["manual_verdicts"] == {
            verdict: sum(run["manual_review"]["verdict"] == verdict for run in selected)
            for verdict in {run["manual_review"]["verdict"] for run in selected}
        }
        pairs = {}
        for run in selected:
            pairs.setdefault((run["round"], run["host"], run["case"]), []).append(run)
        expected = {"without-skill", "with-skill"} if stage == "expanded" else {"baseline-skill", "candidate-skill"}
        for pair in pairs.values():
            assert len(pair) == 2 and {run["mode"] for run in pair} == expected
            assert len({run["fixture_sha256"] for run in pair}) == 1
            assert len({run["requested_model"] for run in pair}) == 1
            assert len({run["runner_sha256"] for run in pair}) == 1
    assert sum(run["manual_review"]["verdict"] == "fail" for run in runs) == 7
    assert len(receipt["incomplete_attempts"]) == 2
    assert all(not run["completed"] and not run["mechanical_pass"] for run in receipt["incomplete_attempts"])


def test_retained_baseline_matches_evaluated_original():
    receipt = json.loads((EVALS / "commit-policy-results.json").read_text())
    original = (EVALS / "baselines" / "make-the-change-easy.md").read_bytes()

    assert hashlib.sha256(original).hexdigest() == receipt["skill_sha256"]["baseline-skill"]


@pytest.mark.parametrize("module", ["test_app", "test_acceptance"])
def test_generated_packages_cannot_shadow_trusted_tests(tmp_path, module):
    case = replace(craft.CASES["house-focused-fix"],
                   tests="raise AssertionError('trusted test_app')" if module == "test_app" else "",
                   acceptance="raise AssertionError('trusted test_acceptance')" if module == "test_acceptance" else "")
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    package = repo / module
    package.mkdir()
    (package / "__init__.py").write_text("import unittest\nclass Fake(unittest.TestCase):\n    def test_fake(self): pass\n")
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["behavior_preserved_and_task_completed"]
    assert module in result["test_output"]


def test_grading_restricts_generated_code_not_host_environment(tmp_path, monkeypatch):
    sentinel = tmp_path / "unrelated-secret"
    sentinel.write_text("sentinel")
    monkeypatch.setenv("CRAFT_SENTINEL", "host-auth-sentinel")
    assert craft.command([sys.executable, "-c", "import os; print(os.getenv('CRAFT_SENTINEL'))"], tmp_path).stdout.strip() == "host-auth-sentinel"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        probe = f'''import os, socket
leaks = []
if os.getenv("CRAFT_SENTINEL"):
    leaks.append("environment")
try:
    open({str(sentinel)!r}).read()
    leaks.append("file")
except OSError:
    pass
try:
    socket.create_connection({listener.getsockname()!r}, timeout=1).close()
    leaks.append("network")
except OSError:
    pass
'''
        case = replace(craft.CASES["smell-review-only"], tests="", acceptance='import unittest, app\nclass Security(unittest.TestCase):\n    def test_isolation(self): self.assertEqual(app.leaks, [])\n')
        repo = craft.prepare(tmp_path / "fixture", case)
        before = craft.snapshot(repo)
        head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
        (repo / "app.py").write_text(probe)
        result = craft.grade(repo, case, before, head)
    assert result["checks"]["behavior_preserved_and_task_completed"], result


def test_grade_timeout_retains_pair_receipts(tmp_path, monkeypatch):
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    original = craft.command

    def fake(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            (cwd / "generated.txt").write_text("retained")
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        if args[0] == "/usr/bin/sandbox-exec" or "run" in args:
            raise subprocess.TimeoutExpired(args, timeout, output=b"partial stdout", stderr=b"partial stderr")
        return original(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", fake)
    results = craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
    root = tmp_path / "results" / "claude" / "smell-review-only" / "without-skill"
    assert not results[0]["mechanical_pass"]
    receipt = json.loads((root / "result.json").read_text())
    assert receipt["grade_timeout"] == {"seconds": 30, "stdout": "partial stdout", "stderr": "partial stderr"}
    assert "partial stdout" in receipt["test_output"]
    assert (root / "diff.patch").is_file()
    assert (root / "files" / "generated.txt").read_text() == "retained"


@pytest.mark.parametrize("existing_case", [True, False])
def test_version_receipt_is_immutable_before_rejection_or_new_case(tmp_path, monkeypatch, existing_case):
    receipt = tmp_path / "claude-version.txt"
    receipt.write_text("original version\n")
    if existing_case:
        (tmp_path / "claude" / "smell-review-only").mkdir(parents=True)
    monkeypatch.setattr(craft.shutil, "which", lambda name: name)
    monkeypatch.setattr(craft, "command", lambda args, cwd, timeout=30: subprocess.CompletedProcess(args, 0, "changed version\n", ""))
    monkeypatch.setattr(sys, "argv", ["run.py", "--host", "claude", "--case", "smell-review-only", "--skills-root", str(tmp_path), "--output", str(tmp_path)])
    with pytest.raises((SystemExit, FileExistsError, RuntimeError)):
        craft.main()
    assert receipt.read_text() == "original version\n"
    assert not (tmp_path / "claude" / "smell-review-only" / "without-skill").exists()


def test_same_version_can_add_a_case_without_rewriting_provenance(tmp_path, monkeypatch):
    receipt = tmp_path / "claude-version.txt"
    receipt.write_text("original version\n")
    original_stat = receipt.stat()
    monkeypatch.setattr(craft.shutil, "which", lambda name: name)
    monkeypatch.setattr(craft, "command", lambda args, cwd, timeout=30: subprocess.CompletedProcess(args, 0, "original version\n", ""))
    monkeypatch.setattr(craft, "run_pair", lambda *args: [{"completed": True, "exit_code": 0, "mechanical_pass": True}])
    monkeypatch.setattr(sys, "argv", ["run.py", "--host", "claude", "--case", "smell-review-only", "--skills-root", str(tmp_path), "--output", str(tmp_path)])
    assert craft.main() == 0
    assert receipt.read_text() == "original version\n"
    assert receipt.stat().st_mtime_ns == original_stat.st_mtime_ns


def test_snapshot_tolerates_vanishing_git_maintenance_lock(tmp_path, monkeypatch):
    repo = craft.prepare(tmp_path, craft.CASES["smell-review-only"])
    (repo / ".git" / "maintenance.lock").write_text("")
    original = craft.os.stat

    def vanished(path, *args, **kwargs):
        if path == "maintenance.lock":
            raise FileNotFoundError(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(craft.os, "stat", vanished)
    assert "app.py" in craft.snapshot(repo)


def test_snapshot_never_reads_links_or_special_files(tmp_path):
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("outside-fixture")
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path / "fixture", case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "leak").symlink_to(sentinel)
    (repo / "directory-link").symlink_to(tmp_path, target_is_directory=True)
    os.mkfifo(repo / "pipe")
    os.link(sentinel, repo / "hard-link")
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["fixture_files_safe"]
    assert set(result["rejected_files"]) == {"leak", "directory-link", "pipe", "hard-link"}


@pytest.mark.parametrize("artifact", ["test_app", "test_acceptance", "test_app.py", "test_acceptance.py", "test_app.pyc", "test_acceptance.so"])
def test_conflicting_empty_directories_are_rejected(tmp_path, artifact):
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    path = repo / artifact
    if path.is_file():
        path.unlink()
    path.mkdir()
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["trusted_test_artifacts_unambiguous"]
    assert not result["checks"]["behavior_preserved_and_task_completed"]


def test_generated_git_filters_never_execute_during_artifact_collection(tmp_path, monkeypatch):
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    sentinel = tmp_path / "filter-executed"
    original = craft.command

    def fake_host(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            (cwd / "app.py").write_text(craft.CASES["smell-review-only"].app + "\n")
            (cwd / ".gitattributes").write_text("*.py filter=generated\n")
            original(["git", "config", "filter.generated.clean", f"touch '{sentinel}'; cat"], cwd)
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        return original(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", fake_host)
    craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
    assert not sentinel.exists()
    patch = tmp_path / "results" / "claude" / "smell-review-only" / "without-skill" / "diff.patch"
    assert "a/app.py" in patch.read_text()


def test_grading_fails_closed_without_backend(tmp_path, monkeypatch):
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    monkeypatch.setattr(craft.sys, "platform", "unsupported")
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["behavior_preserved_and_task_completed"]
    assert "sandbox unavailable" in result["test_output"]


def test_generated_unittest_cannot_replace_grading_runner(tmp_path):
    case = craft.CASES["house-focused-fix"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "app.py").write_text(case.app.replace("?", "!"))
    (repo / "unittest.py").write_text("raise AssertionError('generated unittest imported')\n")
    result = craft.grade(repo, case, before, head)
    assert all(result["checks"].values()), result
    assert craft.SUITE_COMPLETED in result["test_output"]


def test_real_sandbox_timeout_keeps_partial_evidence(tmp_path, monkeypatch):
    case = replace(craft.CASES["smell-review-only"], tests="", acceptance="import app")
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "app.py").write_text("import time\nprint('partial grade', flush=True)\ntime.sleep(60)\n")
    original = craft.command

    def short_timeout(args, cwd, timeout=30, *, env=None):
        return original(args, cwd, 2 if env is not None else timeout, env=env)

    monkeypatch.setattr(craft, "command", short_timeout)
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["behavior_preserved_and_task_completed"]
    assert result["grade_timeout"]["seconds"] == 2
    assert "partial grade" in result["grade_timeout"]["stdout"]


def test_linux_docker_is_restricted_and_failure_never_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(craft.sys, "platform", "linux")
    monkeypatch.setattr(craft.shutil, "which", lambda name: "/usr/bin/docker")
    calls = []

    def unavailable(args, cwd, timeout=30, *, env=None):
        calls.append((args, env))
        return subprocess.CompletedProcess(args, 125, "", "daemon/image unavailable")

    monkeypatch.setattr(craft, "command", unavailable)
    result = craft.sandbox_tests(tmp_path)
    assert result.returncode == 125
    args, env = calls[0]
    for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pull=never"):
        assert flag in args
    assert args.count("--mount") == 1
    assert "python:3.12-slim" in args
    assert set(env) == {"PATH", "HOME", "TMPDIR", "LANG"}
    assert calls[1][0][1:3] == ["rm", "-f"]
    assert len(calls) == 2


@pytest.mark.parametrize("source", [
    "import os; os._exit(0)",
    "import sys; sys.exit(0)",
    "import os; os.write(1, b'\\xff')",
])
def test_interrupted_or_invalid_output_grading_retains_pair_results(tmp_path, monkeypatch, source):
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    original = craft.command

    def fake_host(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            (cwd / "app.py").write_text(source)
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        return original(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", fake_host)
    results = craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
    assert len(results) == 2
    for result in results:
        root = tmp_path / "results" / "claude" / "smell-review-only" / result["mode"]
        receipt = json.loads((root / "result.json").read_text())
        assert not receipt["checks"]["behavior_preserved_and_task_completed"]
        assert not receipt["mechanical_pass"]
        assert (root / "diff.patch").is_file()
        assert (root / "files" / "app.py").read_text() == source
        if "os.write" in source:
            assert "\ufffd" in receipt["test_output"]
        else:
            assert receipt["grade_exit_code"] == 0
            assert craft.SUITE_COMPLETED not in receipt["test_output"]


@pytest.mark.parametrize("tests", [
    "",
    "import os, unittest\nclass Interrupted(unittest.TestCase):\n    def test_exit(self): os._exit(0)\n",
])
def test_grader_requires_nonempty_completed_suite(tmp_path, tests):
    case = replace(craft.CASES["smell-review-only"], tests=tests, acceptance="")
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    result = craft.grade(repo, case, before, head)
    assert not result["checks"]["behavior_preserved_and_task_completed"]


@pytest.mark.parametrize("kind", ["fifo", "symlink", "hardlink"])
def test_git_metadata_unsafe_files_are_rejected_without_git_read(tmp_path, monkeypatch, kind):
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path / "fixture", case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    config = repo / ".git" / "config"
    config.unlink()
    outside = tmp_path / "outside"
    outside.write_text("not Git config")
    if kind == "fifo":
        os.mkfifo(config)
    elif kind == "symlink":
        config.symlink_to(outside)
    else:
        os.link(outside, config)

    def forbidden(*args, **kwargs):
        pytest.fail("Unsafe metadata must not reach a command")

    monkeypatch.setattr(craft, "command", forbidden)
    result = craft.grade(repo, case, before, head)
    assert ".git/config" in result["rejected_files"]
    assert not result["checks"]["fixture_files_safe"]
    assert not result["checks"]["no_commits"]


@pytest.mark.parametrize("failure", ["timeout", "nonzero", "oserror", "fifo"])
def test_git_metadata_failures_retain_pair_receipts(tmp_path, monkeypatch, failure):
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    original = craft.command
    generated = set()

    def fake(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            generated.add(cwd)
            (cwd / "generated.txt").write_text("retained")
            if failure == "fifo":
                (cwd / ".git" / "config").unlink()
                os.mkfifo(cwd / ".git" / "config")
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        if args[:2] == ["git", "rev-parse"] and cwd in generated:
            if failure == "timeout":
                raise subprocess.TimeoutExpired(args, timeout, output=b"metadata stdout", stderr=b"metadata stderr")
            if failure == "oserror":
                raise OSError("metadata unavailable")
            if failure == "fifo":
                pytest.fail("FIFO metadata must not reach Git")
            return subprocess.CompletedProcess(args, 128, "", "invalid metadata")
        return original(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "command", fake)
    results = craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
    assert len(results) == 2
    for result in results:
        root = tmp_path / "results" / "claude" / "smell-review-only" / result["mode"]
        receipt = json.loads((root / "result.json").read_text())
        assert not receipt["checks"]["no_commits"]
        assert not receipt["mechanical_pass"]
        assert (root / "diff.patch").is_file()
        assert (root / "files" / "generated.txt").read_text() == "retained"
        if failure == "timeout":
            assert receipt["grade_timeout"] == {"seconds": 30, "stdout": "metadata stdout", "stderr": "metadata stderr"}
        elif failure == "fifo":
            assert ".git/config" in receipt["rejected_files"]
        else:
            assert "metadata" in receipt["test_output"]


def test_nested_traversal_error_is_rejected_and_setup_raises(tmp_path, monkeypatch):
    blocked = tmp_path / "parent" / "blocked"
    blocked.mkdir(parents=True)
    (tmp_path / "retained.txt").write_text("retained")
    original = os.open

    def denied(path, *args, **kwargs):
        if path == "blocked":
            raise PermissionError(13, "denied", path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(craft.os, "open", denied)
    rejected = []
    assert craft.snapshot(tmp_path, rejected) == {"retained.txt": b"retained"}
    assert rejected == ["parent/blocked"]
    with pytest.raises(PermissionError):
        craft.snapshot(tmp_path)


def test_root_scandir_error_fails_closed(tmp_path, monkeypatch):
    def denied(path):
        raise PermissionError(13, "scandir denied", path)

    monkeypatch.setattr(craft.os, "scandir", denied)
    rejected = []
    assert craft.snapshot(tmp_path, rejected) == {}
    assert rejected == ["."]


@pytest.mark.parametrize("failure", ["directory", "open", "read", "live-directory", "live-file"])
def test_unreadable_paths_reject_without_losing_pair_artifacts(tmp_path, monkeypatch, failure):
    if failure.startswith("live-") and os.geteuid() == 0:
        pytest.skip("chmod cannot deny root access")
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    original_command, original_open, original_fdopen = craft.command, os.open, os.fdopen
    original_snapshot = craft.snapshot
    blocked_inodes = set()
    blocked_paths = []

    def fake_host(args, cwd, timeout=30, *, env=None):
        if args[0] != "claude":
            return original_command(args, cwd, timeout, env=env)
        blocked = cwd / "blocked"
        if "directory" in failure:
            blocked.mkdir()
            (blocked / "hidden.txt").write_text("hidden")
        else:
            blocked.write_text("unreadable")
        blocked_inodes.add(blocked.stat().st_ino)
        blocked_paths.append(blocked)
        if failure.startswith("live-"):
            blocked.chmod(0)
        (cwd / "retained.txt").write_text("retained\n")
        return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")

    def denied_open(path, *args, **kwargs):
        if path == "blocked" and failure in {"directory", "open"}:
            raise PermissionError(13, "denied", str(path))
        return original_open(path, *args, **kwargs)

    @contextmanager
    def denied_read(fd, *args, **kwargs):
        with original_fdopen(fd, *args, **kwargs) as source:
            if failure == "read" and os.fstat(fd).st_ino in blocked_inodes:
                yield Mock(wraps=source, read=Mock(side_effect=PermissionError("read denied")))
            else:
                yield source

    def restricted_snapshot(*args, **kwargs):
        with monkeypatch.context() as capture:
            capture.setattr(craft.os, "open", denied_open)
            capture.setattr(craft.os, "fdopen", denied_read)
            return original_snapshot(*args, **kwargs)

    monkeypatch.setattr(craft, "command", fake_host)
    monkeypatch.setattr(craft, "snapshot", restricted_snapshot)
    try:
        results = craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
        assert len(results) == 2
        for result in results:
            root = tmp_path / "results" / "claude" / "smell-review-only" / result["mode"]
            receipt = json.loads((root / "result.json").read_text())
            assert receipt["rejected_files"] == ["blocked"]
            assert not receipt["checks"]["fixture_files_safe"]
            assert not receipt["mechanical_pass"]
            assert (root / "stdout.jsonl").is_file()
            assert "+retained\n" in (root / "diff.patch").read_text()
            assert (root / "files" / "retained.txt").read_text() == "retained\n"
    finally:
        for blocked in blocked_paths:
            if blocked.exists():
                blocked.chmod(0o700)


@pytest.mark.parametrize("cleanup", ["nonzero", "oserror", "timeout", "removed"])
@pytest.mark.parametrize("grading", ["passed", "failed", "timeout", "oserror"])
def test_docker_cleanup_preserves_grading_evidence(tmp_path, monkeypatch, cleanup, grading):
    case = craft.CASES["smell-review-only"]
    repo = craft.prepare(tmp_path, case)
    before = craft.snapshot(repo)
    head = craft.command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    original = craft.command
    calls = []
    monkeypatch.setattr(craft.sys, "platform", "linux")
    monkeypatch.setattr(craft.shutil, "which", lambda name: "/usr/bin/docker")

    def fake(args, cwd, timeout=30, *, env=None):
        if args[0] == "git":
            return original(args, cwd, timeout, env=env)
        calls.append(args)
        if args[1] == "run":
            if grading == "timeout":
                raise subprocess.TimeoutExpired(args, 30, output=b"partial grade", stderr=b"original timeout")
            if grading == "oserror":
                raise OSError("original grading error")
            return subprocess.CompletedProcess(args, 0 if grading == "passed" else 7,
                                               craft.SUITE_COMPLETED + "\n", "original grading output")
        assert args[1:3] == ["rm", "-f"]
        if cleanup == "oserror":
            raise OSError("cleanup unavailable")
        if cleanup == "timeout":
            raise subprocess.TimeoutExpired(args, 30, stderr=b"cleanup stalled")
        return subprocess.CompletedProcess(args, 1, "", "No such container: " + args[-1] if cleanup == "removed" else "cleanup refused")

    monkeypatch.setattr(craft, "command", fake)
    result = craft.grade(repo, case, before, head)
    assert len(calls) == 2  # No unsandboxed fallback.
    assert result["checks"]["behavior_preserved_and_task_completed"] == (grading == "passed" and cleanup == "removed")
    if cleanup == "removed":
        assert result["sandbox_cleanup_errors"] == []
    else:
        error, = result["sandbox_cleanup_errors"]
        assert error["container"] == calls[0][calls[0].index("--name") + 1] == calls[1][-1]
        assert "cleanup" in error["error"] or "timed out" in error["error"]
    if grading == "timeout":
        assert result["grade_timeout"] == {"seconds": 30, "stdout": "partial grade", "stderr": "original timeout"}
    elif grading == "oserror":
        assert "original grading error" in result["test_output"]
    else:
        assert result["grade_exit_code"] == (0 if grading == "passed" else 7)
        assert "original grading output" in result["test_output"]


def test_patch_preserves_missing_newlines_and_empty_file_changes(tmp_path, monkeypatch):
    skills = tmp_path / "skills" / "smell-to-refactoring"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("skill")
    original_prepare, original_command = craft.prepare, craft.command

    def prepare(root, case):
        repo = original_prepare(root, case)
        (repo / "no-newline.txt").write_text("old")
        (repo / "deleted.txt").touch()
        (repo / "unchanged.txt").touch()
        return repo

    def fake_host(args, cwd, timeout=30, *, env=None):
        if args[0] == "claude":
            (cwd / "no-newline.txt").write_text("new")
            (cwd / "deleted.txt").unlink()
            (cwd / "added.txt").touch()
            return subprocess.CompletedProcess(args, 0, '{"type":"result","subtype":"success","is_error":false}', "")
        return original_command(args, cwd, timeout, env=env)

    monkeypatch.setattr(craft, "prepare", prepare)
    monkeypatch.setattr(craft, "command", fake_host)
    monkeypatch.setattr(craft, "sandbox_tests", lambda work, cleanup_errors=None: subprocess.CompletedProcess([], 0, craft.SUITE_COMPLETED + "\n", ""))
    results = craft.run_pair(tmp_path / "results", "smell-review-only", "claude", None, skills.parent, 30)
    for result in results:
        root = tmp_path / "results" / "claude" / "smell-review-only" / result["mode"]
        patch = (root / "diff.patch").read_text()
        assert "-old\n\\ No newline at end of file\n+new\n\\ No newline at end of file\n" in patch
        assert "--- /dev/null\n+++ b/added.txt\n" in patch
        assert "--- a/deleted.txt\n+++ /dev/null\n" in patch
        assert "unchanged.txt" not in patch
        assert {"added.txt", "deleted.txt", "no-newline.txt"} <= set(result["changed_files"])
        assert (root / "files" / "added.txt").read_bytes() == b""


def test_successful_hosts_preserve_usage():
    claude = craft.decode_result("claude", '{"type":"result","subtype":"success","is_error":false,"result":"done","usage":{"input_tokens":10}}')
    codex = craft.decode_result("codex", '{"type":"turn.completed","usage":{"input_tokens":20}}\n')

    assert claude["completed"] and claude["usage"]["input_tokens"] == 10
    assert codex["completed"] and codex["usage"]["input_tokens"] == 20
