"""Exercise the on-demand wrapper without launching a model or using the network."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
GIT = shutil.which("git")


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    source = tmp_path / "source checkout ' $(not-a-command)"
    for relative in (
        "scripts/setup-agents-md.sh",
        "docs/setup-agents-md.md",
        "templates/AGENTS.md",
    ):
        destination = source / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    # Replace only the copied launcher: capture its interface, not agent output.
    (source / "scripts/coding-agent.py").write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['CAPTURE']).write_text(json.dumps({"
        "'argv': sys.argv[1:], 'cwd': os.getcwd()}))\n"
        "sys.exit(int(os.environ.get('CHILD_STATUS', '0')))\n"
    )
    target = tmp_path / "target repo ' $(not-a-command)"
    target.mkdir()
    subprocess.run([GIT, "init", str(target)], check=True, capture_output=True)
    nested = target / "nested"
    nested.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, executable in (
        ("git", GIT), ("dirname", shutil.which("dirname")),
        ("cat", shutil.which("cat")), ("python3", sys.executable),
    ):
        (bin_dir / name).symlink_to(executable)
    capture = tmp_path / "capture.json"
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("CAPTURE", str(capture))
    return source, target, nested, bin_dir, capture


def invoke(sandbox, *args, cwd=None):
    source, _, nested, _, _ = sandbox
    return subprocess.run(
        [BASH, str(source / "scripts/setup-agents-md.sh"), *args],
        cwd=cwd or nested, capture_output=True, text=True,
    )


def fake_uv(sandbox):
    _, _, _, bin_dir, _ = sandbox
    uv = bin_dir / "uv"
    uv.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "Path(os.environ['CAPTURE'] + '.uv').write_text(json.dumps(args))\n"
        "index = next(i for i, arg in enumerate(args) if arg.endswith('/scripts/coding-agent.py'))\n"
        "os.execv(sys.executable, [sys.executable, *args[index:]])\n"
    )
    uv.chmod(0o755)


@pytest.mark.parametrize("args", [("--help",), ("-h",)])
def test_help_does_not_launch_even_outside_git(sandbox, tmp_path, args):
    fake_uv(sandbox)
    result = invoke(sandbox, *args, cwd=tmp_path)
    assert result.returncode == 0
    assert not sandbox[4].exists()
    assert not Path(str(sandbox[4]) + ".uv").exists()


@pytest.mark.parametrize("args", [
    (), ("--agent",), ("--agent", "other"), ("claude",),
    ("--unknown",), ("--agent", "claude", "extra"),
    ("--agent", "claude", "--agent", "codex"),
    ("--agent", ""), ("--agent", "", "--agent", "claude"),
])
def test_invalid_arguments_do_not_launch(sandbox, args):
    result = invoke(sandbox, *args)
    assert result.returncode != 0
    assert not sandbox[4].exists()


def test_outside_git_does_not_launch(sandbox, tmp_path):
    result = invoke(sandbox, "--agent", "claude", cwd=tmp_path)
    assert result.returncode != 0
    assert not sandbox[4].exists()


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize("runner", ["uv", "python3", "venv"])
def test_launch_preserves_task_and_uses_target_root(sandbox, agent, runner):
    source, target, _, _, capture = sandbox
    if runner == "uv":
        fake_uv(sandbox)
    elif runner == "venv":
        python = target / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
    result = invoke(sandbox, "--agent", agent)
    assert result.returncode == 0
    launched = json.loads(capture.read_text())
    assert Path(launched["cwd"]) == target.resolve()
    assert launched["argv"][:2] == ["--agent", agent]
    assert len(launched["argv"]) == 3
    task = launched["argv"][2]
    workflow = (source / "docs/setup-agents-md.md").read_text()
    assert workflow in task
    assert str(source / "templates/AGENTS.md") in task
    assert str(target) in task
    if runner == "uv":
        argv = json.loads(Path(str(capture) + ".uv").read_text())
        assert argv == [
            "run", "--no-project", "--no-python-downloads", "--no-sync",
            str(source / "scripts/coding-agent.py"),
            "--agent", agent, task,
        ]


@pytest.mark.parametrize("use_uv", [False, True])
def test_child_failure_propagates(sandbox, monkeypatch, use_uv):
    if use_uv:
        fake_uv(sandbox)
    monkeypatch.setenv("CHILD_STATUS", "37")
    result = invoke(sandbox, "--agent", "codex")
    assert result.returncode == 37
    assert sandbox[4].exists()
