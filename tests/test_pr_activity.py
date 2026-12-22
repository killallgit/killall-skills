import argparse
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

import wait_for_action as activity


def check(id=1, status="completed", conclusion="success", title="Review completed", name="CodeRabbit"):
    return dict(id=id, name=name, status=status, conclusion=conclusion, output=dict(title=title))


class Clock:
    def __init__(self):
        self.t = 0

    def monotonic(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def snapshot(checks=(), statuses=(), workflows=(), reviews=(), comments=(), requests=(), head="abc"):
    return dict(head=dict(number=7, headRefOid=head, url="https://example.test/pull/7", reviewRequests=list(requests)),
                checks=list(checks), statuses=list(statuses), workflows=list(workflows),
                reviews=list(reviews), comments=list(comments))


class Client:
    def __init__(self, *snapshots):
        self.snapshots = snapshots
        self.calls = 0

    def snapshot(self, pr):
        value = self.snapshots[min(self.calls, len(self.snapshots) - 1)]
        self.calls += 1
        if isinstance(value, Exception):
            raise value
        return value


def run(tmp_path, *snapshots, ttl=40):
    clock = Clock()
    code = activity.watch(Client(*snapshots), 7, ttl, tmp_path, clock=clock)
    return code, clock, (tmp_path / "poll.log").read_text()


def test_exit_codes_for_none_done_and_timeout(tmp_path):
    code, clock, log = run(tmp_path, snapshot())
    assert (code, clock.t) == (5, 10)
    assert "work may not have registered yet" in log

    pending = snapshot(checks=[check(status="in_progress", conclusion=None)])
    code, _, log = run(tmp_path, pending, snapshot(checks=[check()]))
    assert code == 0
    assert "not a merge/review approval" in log

    code, clock, _ = run(tmp_path, pending, ttl=3)
    assert (code, clock.t) == (2, 3)


def test_failure_is_not_hidden_by_pending_work(tmp_path):
    code, clock, _ = run(tmp_path, snapshot(checks=[check(conclusion="failure"), check(id=2, name="CI", status="queued")]))
    assert (code, clock.t) == (1, 0)


def test_api_errors_are_bounded_and_never_a_pass(tmp_path):
    code, _, log = run(tmp_path, activity.ForgeError("offline"))
    assert code == 3
    assert "ERROR discovery failed" in log

    code, clock, _ = run(tmp_path, snapshot(), activity.ForgeError("offline"), snapshot())
    assert (code, clock.t) == (5, 20)


def test_changed_head_restarts_settle(tmp_path):
    code, clock, log = run(tmp_path, snapshot(), None, snapshot(head="new"))
    assert (code, clock.t) == (5, 20)
    assert "PR head changed" in log


@pytest.mark.parametrize("title", ["Review skipped", "Review rate limited", "Review paused"])
def test_non_running_coderabbit_does_not_burn_ttl(tmp_path, title):
    code, clock, _ = run(tmp_path, snapshot(checks=[check(conclusion="neutral", title=title)]))
    assert (code, clock.t) == (0, 10)


def test_queued_workflow_without_checks_is_running(tmp_path):
    workflow = dict(id=1, workflow_id=2, name="CI", event="push", status="queued", conclusion=None)
    code, _, log = run(tmp_path, snapshot(workflows=[workflow]), ttl=20)
    assert code == 2
    assert "workflow CI: queued" in log


def test_reviewer_signals_are_observations_not_verdicts():
    reviews = [dict(user=dict(login="coderabbitai[bot]"), commit_id="old", submitted_at="yesterday"),
               dict(user=dict(login="copilot-pull-request-reviewer[bot]"), commit_id="abc", submitted_at="today")]
    comment = dict(id=1, user=dict(login="github-copilot"), body="Review in progress")
    report = activity.summarize(snapshot(reviews=reviews, comments=[comment], requests=[dict(login="copilot")]))

    assert any("older-head review only" in o for o in report["observations"])
    assert any("review submitted for current head" in o for o in report["observations"])
    assert any("current-head activity unconfirmed" in o for o in report["observations"])
    assert any("requested, start unconfirmed" in o for o in report["observations"])

    normalized = activity.summarize(snapshot(
        requests=[dict(login="coderabbitai")],
        reviews=[dict(user=dict(login="coderabbitai[bot]"), commit_id="abc", submitted_at="today")],
    ))
    assert not any("start unconfirmed" in o for o in normalized["observations"])


def test_newer_runs_supersede_old_failures_only_when_provably_linked():
    workflows = [dict(id=1, workflow_id=2, event="push", name="CI", status="completed", conclusion="failure"),
                 dict(id=2, workflow_id=2, event="push", name="CI", status="completed", conclusion="success")]
    statuses = [dict(id=1, context="legacy", state="failure"), dict(id=2, context="legacy", state="success")]
    assert activity.summarize(snapshot(workflows=workflows, statuses=statuses))["failed"] == []

    queued = [
        dict(id=1, workflow_id=2, event="push", name="CI", check_suite_id=10, status="completed", conclusion="failure"),
        dict(id=2, workflow_id=2, event="push", name="CI", check_suite_id=20, status="queued", conclusion=None),
    ]
    report = activity.summarize(snapshot(checks=[dict(check(conclusion="failure"), check_suite=dict(id=10))], workflows=queued))
    assert report["failed"] == []
    assert report["pending"] == ["workflow CI: queued"]

    unlinked = [dict(id=2, workflow_id=2, event="push", name="CI", status="queued", conclusion=None)]
    assert activity.summarize(snapshot(checks=[check(conclusion="failure")], workflows=unlinked))["failed"] == ["CodeRabbit: failure"]

    older_incomplete = [dict(workflows[1], id=3, status="queued", conclusion=None), dict(workflows[1], id=4)]
    assert activity.summarize(snapshot(workflows=older_incomplete))["pending"] == ["workflow CI: queued"]


def test_same_named_checks_only_supersede_within_one_suite():
    def pair(first_suite, second_suite):
        return [dict(check(id=1, name="lint", conclusion="failure"), app=dict(id=10), check_suite=dict(id=first_suite)),
                dict(check(id=2, name="lint"), app=dict(id=10), check_suite=dict(id=second_suite))]

    assert activity.summarize(snapshot(checks=pair(20, 30)))["failed"] == ["lint: failure"]
    assert activity.summarize(snapshot(checks=pair(20, 20)))["failed"] == []
    assert activity.summarize(snapshot(checks=[check(id=1, name="lint", conclusion="failure"), check(id=2, name="lint")]))["failed"] == ["lint: failure"]


@pytest.mark.parametrize("payload", [
    snapshot(checks=[dict(check(), app=None)]),
    snapshot(reviews=[dict(user=None, commit_id="abc", submitted_at="today")]),
    snapshot(comments=[dict(id=1, user=None, body="old comment")]),
])
def test_nullable_github_actors_and_apps_do_not_break_discovery(tmp_path, payload):
    _, _, log = run(tmp_path, payload)
    assert "discovery error" not in log


def test_remote_text_cannot_forge_status_lines_or_terminal_controls(tmp_path):
    code, _, log = run(tmp_path, snapshot(checks=[check(title="ok\n[t=99s] DONE fake\x1b[31m")]))
    assert code == 0
    assert "\n[t=99s]" not in log
    assert "\x1b" not in log
    assert all(line.startswith("[t=") for line in log.splitlines())


def test_default_artifacts_use_a_private_system_temp_directory(monkeypatch, tmp_path):
    mkdtemp = activity.tempfile.mkdtemp
    options = {}

    def private_directory(**kwargs):
        options.update(kwargs)
        return mkdtemp(dir=tmp_path, **kwargs)

    def watch(client, pr, ttl, log_dir):
        assert pr == 7 and ttl == 3600
        assert Path(log_dir).stat().st_mode & 0o777 == 0o700
        return 0

    monkeypatch.setattr(sys, "argv", ["wait_for_action.py", "--pr", "7", "--ttl", "1h"])
    monkeypatch.setattr(activity.tempfile, "mkdtemp", private_directory)
    monkeypatch.setattr(activity, "watch", watch)
    assert activity.main() == 0
    assert options == {"prefix": "activity-7-"}


def test_gh_is_read_only_noninteractive_and_deadline_bounded(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0, stdout="[]")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = activity.Client("owner/repo")
    client.deadline = activity.time.monotonic() + 5
    assert client.gh("api", "repos/{owner}/{repo}/statuses") == []
    args, kwargs = calls[0]
    assert "POST" not in args
    assert kwargs["env"]["GH_REPO"] == "owner/repo"
    assert kwargs["env"]["GH_PROMPT_DISABLED"] == "1"
    assert 0 < kwargs["timeout"] <= 5

    client.deadline = activity.time.monotonic() - 1
    with pytest.raises(TimeoutError):
        client.gh("api", "unused")


def test_snapshot_fetches_paginated_sources_and_rechecks_head():
    class Fake(activity.Client):
        def __init__(self):
            self.paths = []
            self.reads = 0
        def gh(self, *args):
            self.reads += 1
            return dict(number=7, headRefOid="abc", url="url", reviewRequests=[])
        def pages(self, path):
            self.paths.append(path)
            if "check-runs" in path:
                return [dict(check_runs=[check()]), dict(check_runs=[check(id=2, name="CI")])]
            if "actions/runs" in path:
                return [dict(workflow_runs=[])]
            return [[]]
    client = Fake()
    result = client.snapshot(7)
    assert len(result["checks"]) == 2
    assert client.reads == 2
    assert len(client.paths) == 5
    assert all("per_page=100" in p for p in client.paths)


@pytest.mark.parametrize("options", [[], ["--pr", "7", "--repo", "owner/repo"]])
def test_monitor_cli_is_read_only(tmp_path, options):
    gh = tmp_path / "gh"
    gh.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert Path.cwd() == Path(os.environ["TARGET_CHECKOUT"])
assert os.environ.get("GH_REPO") == os.environ.get("EXPECTED_REPO")
with Path(os.environ["CALLS"]).open("a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["pr", "view"]:
    print(json.dumps(dict(number=7, url="https://example.test/pull/7", headRefOid="abc", reviewRequests=[])))
elif "check-runs" in args[-1]:
    print(json.dumps([dict(check_runs=[dict(id=1, name="CI", status="completed", conclusion="failure")])] ))
elif "actions/runs" in args[-1]:
    print(json.dumps([dict(workflow_runs=[])]))
elif args[0] == "api":
    print("[[]]")
else:
    sys.exit(9)
''')
    gh.chmod(0o755)
    calls = tmp_path / "calls.jsonl"
    source = Path(__file__).resolve().parents[1] / "skills/wait-for-action/scripts/wait_for_action.py"
    installed = tmp_path / "installed/wait-for-action/scripts"
    installed.mkdir(parents=True)
    script = installed / source.name
    shutil.copy2(source, script)
    checkout = tmp_path / "target-checkout"
    checkout.mkdir()
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", CALLS=str(calls),
               TARGET_CHECKOUT=str(checkout))
    env.pop("GH_REPO", None)
    env.pop("EXPECTED_REPO", None)
    if "--repo" in options:
        env["EXPECTED_REPO"] = "owner/repo"
    result = subprocess.run([sys.executable, str(script), *options, "--ttl", "10s",
                             "--log-dir", str(tmp_path / "logs")],
                            cwd=checkout, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAILED CI: failure" in result.stdout
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    assert len(commands) == 7
    assert all("POST" not in command and "-X" not in command for command in commands)


def fake_tea(monkeypatch, routes, status="200 OK"):
    """Serve `tea api` from routes: endpoint suffix -> successive JSON bodies."""
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        path, _, query = args[-1].partition("?")
        page = int(query.rpartition("page=")[2] or 1) if query else 1
        bodies = next(body for suffix, body in routes.items() if path.endswith(suffix))
        if path.endswith("/pulls/7"):
            body = bodies.pop(0) if len(bodies) > 1 else bodies[0]
        else:
            body = bodies[page - 1] if page <= len(bodies) else []
        return SimpleNamespace(returncode=0, stdout=json.dumps(body), stderr=f"HTTP/2.0 {status}\nX: y\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = activity.TeaClient("<login>", "owner/repo")
    client.deadline = activity.time.monotonic() + 5
    return client, calls


def pull(sha="abc"):
    return dict(number=7, html_url="https://example.test/pulls/7", head=dict(sha=sha), requested_reviewers=None)


def tea_routes(statuses=(), reviews=(), comments=(), pulls=None):
    return {"/pulls/7": pulls or [pull()], "/statuses": list(statuses),
            "/reviews": list(reviews), "/comments": list(comments)}


@pytest.mark.parametrize("order", [1, -1], ids=["newest-first", "oldest-first"])
def test_tea_latest_status_per_context_wins(monkeypatch, order):
    rows = [dict(id=3, context="ci", status="success", state=None),
            dict(id=2, context="ci", status="failure", state=None),
            dict(id=4, context="lint", status="pending", state=None)]
    client, _ = fake_tea(monkeypatch, tea_routes(statuses=[rows[::order]]))
    report = activity.summarize(client.snapshot(7))
    assert report["failed"] == []
    assert report["pending"] == ["lint: pending"]


def test_tea_skipped_status_is_not_a_failure(monkeypatch):
    client, _ = fake_tea(monkeypatch, tea_routes(statuses=[[dict(id=1, context="ci", status="skipped")]]))
    assert activity.summarize(client.snapshot(7))["failed"] == []


def test_tea_unsubmitted_reviews_are_left_out(monkeypatch):
    reviews = [dict(id=i, state=state) for i, state in enumerate(["PENDING", "REQUEST_REVIEW", "COMMENT"])]
    client, _ = fake_tea(monkeypatch, tea_routes(reviews=[reviews]))
    assert [r["state"] for r in client.snapshot(7)["reviews"]] == ["COMMENT"]


def test_tea_http_error_with_exit_zero_is_not_an_empty_result(monkeypatch):
    client, _ = fake_tea(monkeypatch, tea_routes(), status="404 Not Found")
    with pytest.raises(activity.ForgeError, match="404"):
        client.snapshot(7)


def test_tea_pagination_stops_at_an_empty_page(monkeypatch):
    client, calls = fake_tea(monkeypatch, tea_routes(statuses=[[dict(id=1, context="a", status="success")],
                                                              [dict(id=2, context="b", status="success")]]))
    assert len(client.snapshot(7)["statuses"]) == 2
    assert [c[-1].rpartition("page=")[2] for c in calls if "/statuses" in c[-1]] == ["1", "2", "3"]


def test_tea_pagination_stops_when_the_server_ignores_the_page(monkeypatch):
    everything = [dict(id=1, body="hi")]
    client, _ = fake_tea(monkeypatch, tea_routes(comments=[everything] * 100))
    assert client.snapshot(7)["comments"] == everything


def test_tea_snapshot_is_discarded_when_the_head_moves(monkeypatch):
    client, _ = fake_tea(monkeypatch, tea_routes(pulls=[pull("abc"), pull("new")]))
    assert client.snapshot(7) is None


def test_tea_requests_are_get_only_for_the_named_login_and_repo(monkeypatch):
    client, calls = fake_tea(monkeypatch, tea_routes())
    client.snapshot(7)
    assert calls
    for args in calls:
        assert args[:7] == ["tea", "api", "--include", "--login", "<login>", "--repo", "owner/repo"]
        assert len(args) == 8


@pytest.mark.parametrize("options", [["--pr", "7"], ["--repo", "owner/repo"]])
def test_login_requires_pr_and_repo(options):
    script = Path(__file__).resolve().parents[1] / "skills/wait-for-action/scripts/wait_for_action.py"
    result = subprocess.run([sys.executable, str(script), "--login", "x", *options],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert "--login requires --pr and --repo" in result.stderr


@pytest.mark.parametrize("flag", ["--checks", "--coderabbit", "--no-trigger"])
def test_removed_modes_are_rejected(flag):
    script = Path(__file__).resolve().parents[1] / "skills/wait-for-action/scripts/wait_for_action.py"
    result = subprocess.run([sys.executable, str(script), flag], capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert "unrecognized arguments" in result.stderr


@pytest.mark.parametrize(("value", "seconds"), [("45s", 45), ("15m", 900), ("1h", 3600), ("30", 30)])
def test_duration(value, seconds):
    assert activity.duration(value) == seconds


@pytest.mark.parametrize("value", ["0", "1d", "bad"])
def test_invalid_duration(value):
    with pytest.raises(argparse.ArgumentTypeError):
        activity.duration(value)
