import importlib.util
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


def test_successful_hosts_preserve_usage():
    claude = craft.decode_result("claude", '{"type":"result","subtype":"success","is_error":false,"result":"done","usage":{"input_tokens":10}}')
    codex = craft.decode_result("codex", '{"type":"turn.completed","usage":{"input_tokens":20}}\n')

    assert claude["completed"] and claude["usage"]["input_tokens"] == 10
    assert codex["completed"] and codex["usage"]["input_tokens"] == 20
