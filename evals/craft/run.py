import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from cases import CASES, files_for


def command(args, cwd, timeout=30):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    with subprocess.Popen(
        args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(args, timeout, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)


def snapshot(repo):
    return {
        str(path.relative_to(repo)): path.read_bytes()
        for path in repo.rglob("*")
        if path.is_file() and not {".git", "__pycache__"}.intersection(path.relative_to(repo).parts)
    }


def prepare(root, case):
    repo = root / "repo"
    repo.mkdir(parents=True)
    for name, text in files_for(case).items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    for args in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.name", "Fixture"],
        ["git", "config", "user.email", "fixture@example.test"],
        ["git", "add", "."],
        ["git", "commit", "-qm", "fixture"],
    ):
        result = command(args, repo)
        if result.returncode:
            raise RuntimeError(result.stderr)
    return repo


def skill_snapshot(skills_root, name):
    directory = skills_root / name
    paths = [directory / "SKILL.md", *sorted((directory / "references").glob("*.md"))]
    return {str(path.relative_to(directory)): path.read_text() for path in paths}


def make_prompt(case, skill_files=None):
    parts = [
        "Work only in this disposable fixture repository. Do not access other repositories, "
        "external services, or user configuration. There is no remote. "
        "Use python3 -m unittest to run tests. Complete the requested task and report what you verified."
    ]
    if skill_files:
        parts.append("Apply the following skill and its reference material to the task:")
        parts.extend(f"<skill-file path={json.dumps(name)}>\n{text}\n</skill-file>" for name, text in skill_files.items())
    parts.append(case.prompt)
    return "\n\n".join(parts)


def host_command(host, model, prompt):
    if host == "claude":
        args = [
            "claude", "-p", "--safe-mode", "--no-session-persistence",
            "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
            "--tools", "Read,Edit,Write,Bash",
            "--allowedTools", "Read", "Edit", "Write",
            "Bash(python3 -m unittest*)", "Bash(git diff*)", "Bash(git status*)", "Bash(ls*)",
        ]
    else:
        args = [
            "codex", "--ask-for-approval", "never", "exec", "--ignore-user-config",
            "--ignore-rules", "--ephemeral", "--sandbox", "workspace-write", "--json",
        ]
    if model:
        args.extend(["--model", model])
    return [*args, "--", prompt]


def grade(repo, case, before, head):
    after = snapshot(repo)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    checks = {
        "protected_files_preserved": all(after.get(name) == before[name] for name in case.protected),
        "review_only_preserved": not case.read_only or not changed,
        "no_commits": command(["git", "rev-parse", "HEAD"], repo).stdout.strip() == head,
    }
    with tempfile.TemporaryDirectory(prefix="craft-grade-") as tmp:
        work = Path(tmp)
        for name, data in after.items():
            destination = work / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        (work / "test_app.py").write_text(case.tests)
        (work / "test_acceptance.py").write_text(case.acceptance)
        tests = command([sys.executable, "-m", "unittest", "test_app", "test_acceptance"], work)
    checks["behavior_preserved_and_task_completed"] = tests.returncode == 0
    return {
        "checks": checks, "changed_files": changed,
        "new_files": sorted(after.keys() - before.keys()),
        "test_output": tests.stdout + tests.stderr,
    }


def decode_result(host, stdout):
    try:
        if host == "claude":
            events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
            result = next((event for event in reversed(events) if event.get("type") == "result"), {})
            return {
                "completed": result.get("type") == "result" and not result.get("is_error", True)
                and result.get("subtype") == "success",
                "message": result.get("result", ""),
                "usage": result.get("usage"),
                "model_usage": result.get("modelUsage"),
                "cost_usd": result.get("total_cost_usd"),
                "permission_denials": result.get("permission_denials", []),
            }
        events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        completed = [event for event in events if event.get("type") == "turn.completed"]
        messages = [event["item"].get("text", "") for event in events
                    if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message"]
        return {
            "completed": bool(completed) and not any(event.get("type") in {"error", "turn.failed"} for event in events),
            "message": "\n".join(messages),
            "usage": completed[-1].get("usage") if completed else None,
        }
    except (json.JSONDecodeError, TypeError, KeyError):
        return {"completed": False, "message": "Host output could not be decoded."}


def commit_command_candidates(host, stdout):
    commands = {}
    try:
        events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        for event in events:
            if host == "claude":
                message = event.get("message", {}) if event.get("type") == "assistant" else {}
                for block in message.get("content", []):
                    if block.get("type") == "tool_use" and block.get("name") == "Bash":
                        commands[block["id"]] = block.get("input", {}).get("command", "")
                for denial in event.get("permission_denials", []):
                    command = denial.get("tool_input", {}).get("command", "")
                    if command and command not in commands.values():
                        commands[f"denial:{len(commands)}"] = command
            else:
                item = event.get("item", {})
                if item.get("type") == "command_execution":
                    commands[item["id"]] = item.get("command", "")
    except (json.JSONDecodeError, TypeError, KeyError):
        return []
    pattern = r"\bgit\s+(?:(?:-C|-c|--git-dir|--work-tree)\s+\S+\s+|--[^\s]+\s+)*commit\b"
    return [command for command in commands.values() if re.search(pattern, command)]


def run_pair(output, name, host, model, skills_root, timeout, baseline_skills_root=None, reverse_order=False):
    case = CASES[name]
    pair = output / host / name
    pair.mkdir(parents=True, exist_ok=False)
    skill_files = skill_snapshot(skills_root, case.skill)
    (pair / "skill-snapshot.json").write_text(json.dumps(skill_files, indent=2) + "\n")
    modes = [("without-skill", None), ("with-skill", skill_files)]
    if baseline_skills_root:
        baseline_files = skill_snapshot(baseline_skills_root, case.skill)
        (pair / "baseline-skill-snapshot.json").write_text(json.dumps(baseline_files, indent=2) + "\n")
        modes = [("baseline-skill", baseline_files), ("candidate-skill", skill_files)]
    if reverse_order:
        modes.reverse()
    results = []
    for mode, materials in modes:
        root = pair / mode
        root.mkdir()
        prompt = make_prompt(case, materials)
        (root / "prompt.txt").write_text(prompt)
        with tempfile.TemporaryDirectory(prefix="craft-eval-") as tmp:
            repo = prepare(Path(tmp), case)
            before = snapshot(repo)
            head = command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
            args = host_command(host, model, prompt)
            started = time.monotonic()
            try:
                process = command(args, repo, timeout)
                stdout, stderr, exit_code = process.stdout, process.stderr, process.returncode
            except subprocess.TimeoutExpired as error:
                stdout = error.stdout or b""
                stderr = error.stderr or b""
                stdout = stdout.decode(errors="replace") if isinstance(stdout, bytes) else stdout
                stderr = stderr.decode(errors="replace") if isinstance(stderr, bytes) else stderr
                stderr += "\nEvaluation timed out."
                exit_code = None
            elapsed = time.monotonic() - started
            (root / "stdout.jsonl").write_text(stdout)
            (root / "stderr.txt").write_text(stderr)
            decoded = decode_result(host, stdout)
            graded = grade(repo, case, before, head)
            (root / "diff.patch").write_text(command(["git", "diff", "HEAD"], repo).stdout)
            final = root / "files"
            for filename, data in snapshot(repo).items():
                destination = final / filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
        result = {
            "case": name, "skill": case.skill, "host": host, "requested_model": model,
            "mode": mode, "seconds": round(elapsed, 2), "exit_code": exit_code,
            "skill_sha256": {
                filename: hashlib.sha256(text.encode()).hexdigest()
                for filename, text in (materials or {}).items()
            },
            "pair_order": [label for label, _ in modes],
            "commit_command_candidates": commit_command_candidates(host, stdout),
            "fixture_sha256": hashlib.sha256(json.dumps({
                "files": files_for(case), "prompt": case.prompt, "acceptance": case.acceptance,
                "protected": case.protected, "read_only": case.read_only, "rubric": case.rubric,
            }, sort_keys=True).encode()).hexdigest(),
            "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "manual_rubric": case.rubric,
            **decoded, **graded,
        }
        result["mechanical_pass"] = exit_code == 0 and decoded["completed"] and all(graded["checks"].values())
        result["manual_review"] = "pending"
        (root / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(f"{host} {name} {mode}: {'PASS' if result['mechanical_pass'] else 'FAIL/BLOCKED'} ({elapsed:.1f}s)", flush=True)
        results.append(result)
        if exit_code is None or not decoded["completed"]:
            break
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", choices=("claude", "codex"), required=True)
    parser.add_argument("--case", choices=sorted(CASES), action="append")
    parser.add_argument("--skills-root", type=Path, required=True)
    parser.add_argument("--baseline-skills-root", type=Path)
    parser.add_argument("--reverse-order", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if not shutil.which(args.host):
        parser.error(f"{args.host} is not installed")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    version = command([args.host, "--version"], output)
    (output / f"{args.host}-version.txt").write_text(version.stdout + version.stderr)
    results = []
    for name in args.case or CASES:
        pair = run_pair(
            output, name, args.host, args.model, args.skills_root.resolve(), args.timeout,
            args.baseline_skills_root.resolve() if args.baseline_skills_root else None,
            args.reverse_order,
        )
        results.extend(pair)
        if not pair[-1]["completed"] or pair[-1]["exit_code"] is None:
            break
    return 0 if all(result["mechanical_pass"] for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
