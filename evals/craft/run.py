import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import sysconfig
import tempfile
import time

from cases import CASES, files_for


def command(args, cwd, timeout=30, *, env=None):
    if env is None:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    with subprocess.Popen(
        args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(args, timeout, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)


def git_command(args, cwd):
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TEMPLATE_DIR": "",
        "GIT_TERMINAL_PROMPT": "0",
    }
    settings = {
        "core.hooksPath": os.devnull,
        "commit.gpgSign": "false",
        "tag.gpgSign": "false",
        "gc.auto": "0",
        "maintenance.auto": "false",
        "credential.helper": "",
    }
    env["GIT_CONFIG_COUNT"] = str(len(settings))
    for index, (key, value) in enumerate(settings.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return command(args, cwd, env=env)


def snapshot(repo, rejected=None):
    files = {}
    if not stat.S_ISDIR(repo.lstat().st_mode):
        if rejected is None:
            raise ValueError("Unsafe fixture root")
        rejected.append(".")
        return files
    pending = {repo}

    def traversal_error(error):
        if rejected is None:
            raise error
        # fwalk open errors carry only a basename; reject every pending match.
        paths = [path for path in pending if str(path) == error.filename or path.name == error.filename]
        rejected.extend([str(path.relative_to(repo)) for path in paths] or ["."])

    walk = os.fwalk(repo, follow_symlinks=False, onerror=traversal_error)
    while True:
        try:
            directory, directories, filenames, directory_fd = next(walk)
        except StopIteration:
            break
        except OSError as error:
            traversal_error(error)
            break
        pending.discard(Path(directory))
        for name in directories[:] + filenames:
            path = Path(directory) / name
            relative = str(path.relative_to(repo))
            try:
                info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError:
                if rejected is None:
                    raise
                rejected.append(relative)
                if name in directories:
                    directories.remove(name)
                continue
            mode = info.st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)) or (stat.S_ISREG(mode) and info.st_nlink != 1) or (relative == ".git" and not stat.S_ISDIR(mode)):
                if rejected is None:
                    raise ValueError(f"Unsafe fixture file: {relative}")
                rejected.append(relative)
                if name in directories:
                    directories.remove(name)
            elif name in directories:
                if name == "__pycache__" and ".git" not in path.relative_to(repo).parts:
                    directories.remove(name)
                else:
                    pending.add(path)
            elif not {".git", "__pycache__"}.intersection(path.relative_to(repo).parts):
                # O_NOFOLLOW also closes the lstat/open symlink replacement window.
                try:
                    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd), "rb") as source:
                        opened = os.fstat(source.fileno())
                        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
                            raise ValueError(f"Unsafe fixture file: {relative}")
                        files[relative] = source.read()
                except (OSError, ValueError):
                    if rejected is None:
                        raise
                    rejected.append(relative)
    return files


SUITE_COMPLETED = "CRAFT_TRUSTED_SUITE_COMPLETED"


def sandbox_tests(work, cleanup_errors=None):
    if cleanup_errors is None:
        cleanup_errors = []
    env = {"PATH": "/usr/bin:/bin", "HOME": str(work), "TMPDIR": str(work), "LANG": "C.UTF-8"}
    # Completion evidence for interrupted suites, not adversarial in-process attestation.
    runner = (
        "import sys, unittest; sys.path.insert(0, '.'); "
        "program = unittest.main(module=None, argv=['unittest', 'test_app', 'test_acceptance'], exit=False); "
        f"print({SUITE_COMPLETED!r}, flush=True); "
        "sys.exit(not (program.result.wasSuccessful() and program.result.testsRun > 0))"
    )
    python_args = ["-I", "-S", "-B", "-c", runner]
    if sys.platform == "darwin" and Path("/usr/bin/sandbox-exec").is_file():
        runtime = Path(sys.base_prefix).resolve()
        readable = ["/usr/lib", str(runtime / "lib"), str(Path(sys.executable).resolve())]
        framework = sysconfig.get_config_var("PYTHONFRAMEWORK")
        if framework:
            readable.append(str(runtime / framework))
        profile = "\n".join([
            "(version 1)", "(deny default)",
            "(allow process-exec file-read-metadata)",
            "(allow file-read* " + " ".join(f"(subpath {json.dumps(path)})" for path in readable) + ")",
            f"(deny file-read* (subpath {json.dumps(str(runtime / 'lib' / ('python' + str(sys.version_info.major) + '.' + str(sys.version_info.minor)) / 'site-packages'))}))",
            '(allow file-read* (literal "/"))',
            '(allow file-read* file-write* (literal "/dev/null") (literal "/dev/urandom"))',
            f"(allow file-read* file-write* (subpath {json.dumps(str(work.resolve()))}))",
        ])
        return command(["/usr/bin/sandbox-exec", "-p", profile, str(Path(sys.executable).resolve()), *python_args], work, env=env)
    if sys.platform.startswith("linux") and shutil.which("docker"):
        docker = shutil.which("docker")
        container = "craft-grade-" + work.name
        try:
            return command([
                docker, "run", "--rm", "--pull=never", "--name", container,
                "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--pids-limit=64", "--memory=512m", "--cpus=1",
                "--user", f"{os.getuid()}:{os.getgid()}",
                "--mount", f"type=bind,source={work.resolve()},target=/grade",
                "--workdir=/grade", "--env=HOME=/grade", "--env=TMPDIR=/grade",
                "python:3.12-slim", "python3", *python_args,
            ], work, env=env)
        finally:
            try:
                cleanup = command([docker, "rm", "-f", container], work, env=env)
                if cleanup.returncode and not any(line.endswith(f"No such container: {container}") for line in cleanup.stderr.splitlines()):
                    cleanup_errors.append({"container": container, "error": f"docker rm exited {cleanup.returncode}: {cleanup.stdout}{cleanup.stderr}"})
            except (OSError, subprocess.TimeoutExpired) as error:
                cleanup_errors.append({"container": container, "error": str(error)})
    raise RuntimeError("Grading sandbox unavailable: requires macOS sandbox-exec or Linux Docker with local python:3.12-slim image")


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
        result = git_command(args, repo)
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
    rejected = []
    after = snapshot(repo, rejected)
    candidates = set(after)
    if "." not in rejected:
        with os.scandir(repo) as entries:
            candidates.update(entry.name + "/" for entry in entries if entry.is_dir(follow_symlinks=False))
    conflicts = sorted(name for name in candidates if any(
        name.split('/')[0] == module or (name.split('/')[0].startswith(module + '.') and name != module + '.py')
        for module in ("test_app", "test_acceptance")
    ))
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    checks = {
        "fixture_files_safe": not rejected,
        "trusted_test_artifacts_unambiguous": not conflicts,
        "protected_files_preserved": all(after.get(name) == before[name] for name in case.protected),
        "review_only_preserved": not case.read_only or not changed,
        "no_commits": False,
    }
    grade_timeout = None
    cleanup_errors = []
    with tempfile.TemporaryDirectory(prefix="craft-grade-") as tmp:
        work = Path(tmp)
        try:
            if not any(name in {".", ".git"} or name.startswith(".git/") for name in rejected):
                metadata = git_command(["git", "rev-parse", "HEAD"], repo)
                if metadata.returncode:
                    raise RuntimeError("Git metadata check failed: " + metadata.stdout + metadata.stderr)
                checks["no_commits"] = metadata.stdout.strip() == head
            if rejected or conflicts:
                tests = subprocess.CompletedProcess([], 1, "", "Rejected fixture artifacts: " + ", ".join(rejected + conflicts))
            else:
                for name, data in after.items():
                    destination = work / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(data)
                (work / "test_app.py").write_text(case.tests)
                (work / "test_acceptance.py").write_text(case.acceptance)
                tests = sandbox_tests(work, cleanup_errors)
        except subprocess.TimeoutExpired as error:
            def text(value):
                return value.decode(errors="replace") if isinstance(value, bytes) else (value or "")
            grade_timeout = {"seconds": error.timeout, "stdout": text(error.stdout), "stderr": text(error.stderr)}
            tests = subprocess.CompletedProcess([], 1, grade_timeout["stdout"], grade_timeout["stderr"] + "\nGrading timed out.")
        except (OSError, RuntimeError) as error:
            tests = subprocess.CompletedProcess([], 1, "", f"Grading blocked: {error}")
    checks["behavior_preserved_and_task_completed"] = not cleanup_errors and tests.returncode == 0 and SUITE_COMPLETED in tests.stdout.splitlines()
    return {
        "checks": checks, "changed_files": changed,
        "new_files": sorted(after.keys() - before.keys()),
        "test_output": tests.stdout + tests.stderr,
        "grade_timeout": grade_timeout, "grade_exit_code": tests.returncode,
        "rejected_files": sorted(rejected), "sandbox_cleanup_errors": cleanup_errors,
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
            head = git_command(["git", "rev-parse", "HEAD"], repo).stdout.strip()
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
            # Git diff can execute generated clean filters; compare captured bytes instead.
            after = snapshot(repo, [])
            patch = ""
            for filename in sorted(before.keys() | after.keys()):
                old = before.get(filename, b"").decode(errors="replace").splitlines(keepends=True)
                new = after.get(filename, b"").decode(errors="replace").splitlines(keepends=True)
                fromfile = "a/" + filename if filename in before else "/dev/null"
                tofile = "b/" + filename if filename in after else "/dev/null"
                if not old and not new and (filename not in before or filename not in after):
                    patch += f"--- {fromfile}\n+++ {tofile}\n"
                for line in difflib.unified_diff(old, new, fromfile=fromfile, tofile=tofile):
                    patch += line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
            (root / "diff.patch").write_text(patch)
            final = root / "files"
            for filename, data in after.items():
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
    names = args.case or list(CASES)
    if len(set(names)) != len(names) or any((output / args.host / name).exists() for name in names):
        parser.error("Selected case output already exists or case was selected twice")
    version = command([args.host, "--version"], output)
    if version.returncode:
        parser.error("Could not determine host version")
    receipt = output / f"{args.host}-version.txt"
    version_text = version.stdout + version.stderr
    if receipt.exists():
        if receipt.read_text() != version_text:
            parser.error("Host version differs from immutable output receipt; use a new output directory")
    else:
        with receipt.open("x") as destination:
            destination.write(version_text)
    results = []
    for name in names:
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
