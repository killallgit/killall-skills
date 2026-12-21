"""Exercise release-it against disposable repositories, never GitHub or npm."""
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys

import pytest
import yaml

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def run(cwd, *args, check=True):
    env = {key: value for key, value in os.environ.items()
           if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}}
    return subprocess.run(args, cwd=cwd, env=env, check=check, capture_output=True,
                          text=True, timeout=90)


def git(cwd, *args):
    return run(cwd, "git", *args).stdout.strip()


@pytest.fixture
def checkout(tmp_path):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    clone = tmp_path / "checkout"
    git(tmp_path, "clone", str(origin), str(clone))
    git(clone, "config", "user.name", "Release test")
    git(clone, "config", "user.email", "release@example.test")
    git(clone, "config", "core.excludesFile", os.devnull)
    (clone / "scripts").mkdir()
    for name in ("generate_manifests.py", "marketplace.config.json"):
        shutil.copy2(ROOT / "scripts" / name, clone / "scripts" / name)
    config_path = clone / "scripts/marketplace.config.json"
    config = json.loads(config_path.read_text())
    config["version"] = "1.0.0"
    config_path.write_text(json.dumps(config))
    shutil.copy2(ROOT / ".release-it.mjs", clone / ".release-it.mjs")
    shutil.copytree(ROOT / ".github/release-hooks", clone / ".github/release-hooks")
    git(clone, "config", "core.hooksPath", ".github/release-hooks")
    (clone / "CHANGELOG.md").write_text("# Changelog\n")
    (clone / ".gitignore").write_text("node_modules\n")
    (clone / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
    skill = clone / "skills/example"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: example\ndescription: Example skill\n---\n")
    run(clone, sys.executable, "scripts/generate_manifests.py")
    git(clone, "add", ".")
    git(clone, "commit", "-m", "chore: initial version")
    git(clone, "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    git(clone, "push", "--atomic", "-u", "origin", "main", "v1.0.0")
    return clone, origin


def test_fixture_does_not_track_local_dependencies(checkout):
    clone, _ = checkout

    assert git(clone, "ls-files", "node_modules") == ""


def release(clone):
    return run(clone, "node", str(ROOT / "node_modules/release-it/bin/release-it.js"),
               "--ci", "--config", ".release-it.mjs", "--no-github", check=False)


def commit(clone, message):
    (clone / "change.txt").write_text(message)
    git(clone, "add", ".")
    git(clone, "commit", "-m", message)
    git(clone, "push")


@pytest.mark.parametrize("main_advanced", [False, True], ids=["current", "superseded"])
def test_release_step_publishes_only_the_checked_main(checkout, tmp_path, monkeypatch, main_advanced):
    clone, origin = checkout
    checked = git(clone, "rev-parse", "HEAD")
    publisher = tmp_path / "publisher"
    git(tmp_path, "clone", str(origin), str(publisher))
    if main_advanced:
        commit(clone, "fix: advance main after the release job checked out")

    workflow = yaml.safe_load((ROOT / ".github/workflows/manifests.yml").read_text())
    steps = workflow["jobs"]["release"]["steps"]
    publish = next(step["run"] for step in steps if step.get("name") == "Publish release")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    npm = bin_dir / "npm"
    npm.write_text('#!/bin/sh\nprintf "%s\\n" "$*" > "$PUBLISH_TRACE"\n')
    npm.chmod(0o755)
    trace = tmp_path / "publish-trace"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GITHUB_SHA", checked)
    monkeypatch.setenv("PUBLISH_TRACE", str(trace))

    result = run(publisher, "bash", "-e", "-c", publish)

    if main_advanced:
        assert "Skipping release" in result.stdout
        assert not trace.exists()
    else:
        assert trace.read_text() == "run release\n"


@pytest.mark.parametrize(("message", "version"), [
    ("fix: correct a workflow", "1.0.1"),
    ("feat: add a workflow", "1.1.0"),
    ("feat!: remove an old workflow", "2.0.0"),
    ("docs: explain installation", "1.0.1"),
    ("chore: release validation improvements", "1.0.1"),
    ("fix: change the interface\n\nBREAKING CHANGE: old options are removed", "2.0.0"),
    ("Update documentation", "1.0.1"),
])
def test_release_bumps_regenerates_and_atomically_pushes(checkout, message, version):
    clone, origin = checkout
    commit(clone, message)

    result = release(clone)

    assert result.returncode == 0, result.stdout + result.stderr
    tag = f"v{version}"
    assert git(origin, "rev-parse", f"{tag}^{{commit}}") == git(origin, "rev-parse", "main")
    assert git(clone, "log", "-1", "--format=%s") == f"chore: release {tag}"
    assert json.loads((clone / "scripts/marketplace.config.json").read_text())["version"] == version
    for path in (".claude-plugin/marketplace.json", ".cursor-plugin/marketplace.json",
                 ".github/plugin/marketplace.json"):
        catalog = json.loads((clone / path).read_text())
        assert all(plugin["version"] == version for plugin in catalog["plugins"])
    assert version in (clone / "CHANGELOG.md").read_text()
    assert git(clone, "status", "--porcelain") == ""


def test_queued_release_can_follow_an_already_released_main(checkout):
    clone, origin = checkout
    commit(clone, "fix: update a workflow")
    first = release(clone)
    assert first.returncode == 0, first.stdout + first.stderr

    second = release(clone)

    assert second.returncode == 0, second.stdout + second.stderr
    assert git(origin, "rev-parse", "v1.0.2^{commit}") == git(origin, "rev-parse", "main")


def test_release_rejects_non_main_branches(checkout):
    clone, origin = checkout
    commit(clone, "fix: update a workflow")
    git(clone, "switch", "-c", "feature")

    result = release(clone)

    assert result.returncode != 0
    assert git(origin, "tag", "--list") == "v1.0.0"


def test_release_publishes_nothing_when_generation_check_fails(checkout):
    clone, origin = checkout
    (clone / ".claude-plugin/marketplace.json").write_text("{}\n")
    commit(clone, "fix: leave a stale catalog")
    head = git(origin, "rev-parse", "main")

    result = release(clone)

    assert result.returncode != 0
    assert git(origin, "rev-parse", "main") == head
    assert git(origin, "tag", "--list") == "v1.0.0"


def test_release_publishes_nothing_when_atomic_push_is_rejected(checkout):
    clone, origin = checkout
    commit(clone, "fix: test push rejection")
    head = git(origin, "rev-parse", "main")
    hook = origin / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)

    result = release(clone)

    assert result.returncode != 0
    assert git(origin, "rev-parse", "main") == head
    assert git(origin, "tag", "--list") == "v1.0.0"
    assert git(clone, "tag", "--list") == "v1.0.0"


def test_losing_publisher_cannot_delete_a_competing_publishers_tag(checkout, tmp_path):
    loser, origin = checkout
    commit(loser, "fix: exercise competing publishers")
    winner = tmp_path / "winner"
    git(tmp_path, "clone", str(origin), str(winner))
    git(winner, "config", "user.name", "Release test")
    git(winner, "config", "user.email", "release@example.test")
    git(winner, "config", "core.hooksPath", ".github/release-hooks")
    (winner / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
    hooks = loser / ".git/race-hooks"
    hooks.mkdir()
    safe_hook = loser / ".github/release-hooks/pre-push"
    executable = ROOT / "node_modules/release-it/bin/release-it.js"
    command = shlex.join(["node", str(executable), "--ci", "--config", ".release-it.mjs", "--no-github"])
    hook = hooks / "pre-push"
    hook.write_text(
        "#!/bin/sh\n"
        'if [ ! -f .git/race-started ]; then\n'
        '  touch .git/race-started\n'
        f"  (cd {shlex.quote(str(winner))} && {command}) </dev/null >&2 || exit 1\n"
        "fi\n"
        f"exec {shlex.quote(str(safe_hook))} \"$@\"\n"
    )
    hook.chmod(0o755)
    git(loser, "config", "core.hooksPath", str(hooks))

    result = release(loser)

    assert result.returncode != 0
    assert git(origin, "rev-parse", "v1.0.1^{commit}") == git(origin, "rev-parse", "main")
    assert git(origin, "tag", "--list") == "v1.0.0\nv1.0.1"
