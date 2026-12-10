import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "coding-agent.py"


@pytest.fixture
def launcher():
    spec = importlib.util.spec_from_file_location("code_launcher", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "checkout"
    for relative in ("scripts/coding-agent.py", "templates/AGENTS.md", "templates/coder.md"):
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    return root


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    capture = tmp_path / "capture.json"
    for agent in ("claude", "codex"):
        executable = bin_dir / agent
        executable.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "Path(os.environ['CAPTURE']).write_text(json.dumps({"
            "'argv': sys.argv[1:], 'cwd': os.getcwd()}))\n"
            "sys.exit(int(os.environ.get('CHILD_STATUS', '0')))\n"
        )
        executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("CAPTURE", str(capture))
    return capture


def invoke(checkout, cwd, *arguments):
    return subprocess.run(
        [sys.executable, str(checkout / "scripts/coding-agent.py"), *arguments],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize("task", [
    "Fix 'quoted' text\nand $(do not execute); --help",
    "--dangerously-skip-permissions",
    "auth",
    "update",
])
def test_launch_injects_exact_templates_and_preserves_task_and_cwd(
    checkout, tmp_path, fake_cli, agent, task
):
    result = invoke(checkout, tmp_path, "--agent", agent, "--", task)
    assert result.returncode == 0
    captured = json.loads(fake_cli.read_text())
    assert captured["cwd"] == str(tmp_path)
    argv = captured["argv"]
    if agent == "claude":
        assert argv[0] == "--append-system-prompt"
        assert argv[2:] == ["--", "# Task\n\n" + task]
        context = argv[1]
    else:
        assert argv[:1] == ["--"]
        assert len(argv) == 2
        context = argv[1]
        assert context.endswith("\n\n# Task\n\n" + task)
    assert (checkout / "templates/AGENTS.md").read_text() in context
    assert (checkout / "templates/coder.md").read_text() in context


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_print_context_does_not_spawn_and_reads_templates_fresh(
    checkout, tmp_path, fake_cli, agent
):
    for revision in ("first", "second"):
        path = checkout / "templates/AGENTS.md"
        canonical = (
            "<!-- BEGIN KILLALL AGENTS.md -->\n"
            f"{revision}\n<!-- END KILLALL AGENTS.md -->\n"
        )
        path.write_text(canonical)
        result = invoke(checkout, tmp_path, "--agent", agent, "--print-context", "task")
        assert result.returncode == 0
        assert canonical in result.stdout
        assert (checkout / "templates/coder.md").read_text() in result.stdout
        assert not fake_cli.exists()


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_returns_child_exit_status(checkout, tmp_path, fake_cli, monkeypatch, agent):
    monkeypatch.setenv("CHILD_STATUS", "19")
    assert invoke(checkout, tmp_path, "--agent", agent, "task").returncode == 19


@pytest.mark.parametrize("relative", ["templates/AGENTS.md", "templates/coder.md"])
@pytest.mark.parametrize(
    "damage", ["missing", "unreadable", "invalid", "reversed", "duplicate", "encoding", "empty"]
)
def test_bad_templates_fail_before_spawn(checkout, tmp_path, fake_cli, relative, damage):
    path = checkout / relative
    text = path.read_text()
    if damage == "missing":
        path.unlink()
    elif damage == "unreadable":
        path.unlink()
        path.mkdir()
    elif damage == "invalid":
        path.write_text("no template markers")
    elif damage == "reversed":
        path.write_text("\n".join(reversed(text.splitlines())))
    elif damage == "encoding":
        path.write_bytes(b"\xff")
    elif damage == "empty":
        path.write_text(text.splitlines()[0] + "\n" + text.splitlines()[-1])
    else:
        path.write_text(text + text)
    assert invoke(checkout, tmp_path, "--agent", "claude", "task").returncode == 2
    assert not fake_cli.exists()


@pytest.mark.parametrize("arguments", [[], ["task"], ["--agent", "claude"],
    ["--agent", "other", "task"], ["--agent", "claude", "  \n"],
    ["--agent", "claude", "task", "--unknown"]])
def test_invalid_arguments_fail_before_spawn(checkout, tmp_path, fake_cli, arguments):
    assert invoke(checkout, tmp_path, *arguments).returncode == 2
    assert not fake_cli.exists()


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_missing_cli_returns_clean_failure(checkout, tmp_path, monkeypatch, agent):
    monkeypatch.setenv("PATH", str(tmp_path / "absent"))
    assert invoke(checkout, tmp_path, "--agent", agent, "task").returncode == 127


def test_documented_launcher_commands_do_not_sync_target_project(launcher):
    commands = [line for line in (ROOT / "README.md").read_text().splitlines()
                if line.startswith("uv run ") and "scripts/coding-agent.py" in line]
    commands.append(launcher.__doc__.split("Usage: ", 1)[1].splitlines()[0])
    assert len(commands) == 3
    assert all(command.startswith("uv run --no-project --no-python-downloads --no-sync ")
               for command in commands)


def test_unreadable_template_preserves_concrete_error(launcher, tmp_path):
    with pytest.raises(FileNotFoundError):
        launcher.read_template(tmp_path / "missing", "AGENTS.md")
    with pytest.raises(IsADirectoryError):
        launcher.read_template(tmp_path, "AGENTS.md")


def test_invalid_markers_raise_value_error(launcher, tmp_path):
    path = tmp_path / "template"
    path.write_text("unmarked")
    with pytest.raises(ValueError):
        launcher.read_template(path, "AGENTS.md")
