"""Exercise the repository's agent recipes without network or cluster access."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def recipe(agent, section, language):
    text = (ROOT / "agent-definitions/claude" / f"engineering-{agent}.md").read_text()
    return text.split(section, 1)[1].split(f"```{language}\n", 1)[1].split("```", 1)[0]


@pytest.fixture
def git_workflow(tmp_path):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    work.mkdir()
    env = {
        **os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_MERGE_AUTOEDIT": "no", "GIT_EDITOR": "true",
    }

    def git(*args, cwd=work, check=True):
        return subprocess.run(
            ["git", *args], cwd=cwd, env=env, check=check,
            capture_output=True, text=True,
        )

    git("init", "--bare", str(remote))
    git("init", "-b", "main")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.test")
    (work / "base").write_text("base\n")
    git("add", ".")
    git("commit", "-m", "base")
    git("remote", "add", "origin", str(remote))
    git("push", "-u", "origin", "main")
    git("switch", "-c", "feat/my-feature")
    (work / "feature").write_text("feature\n")
    git("add", ".")
    git("commit", "-m", "feature")
    git("push", "-u", "origin", "feat/my-feature")
    return work, remote, env, git


def run_finishing_recipe(work, env):
    return subprocess.run(
        ["bash", "-c", recipe("git-workflow-master", "### Finishing a Branch", "bash")],
        cwd=work, env=env, capture_output=True, text=True,
    )


def test_finishing_recipe_publishes_feature_before_deleting_branch(git_workflow):
    work, remote, env, git = git_workflow
    feature = git("rev-parse", "HEAD").stdout.strip()
    result = run_finishing_recipe(work, env)
    assert result.returncode == 0, result.stderr
    git("--git-dir", str(remote), "merge-base", "--is-ancestor", feature, "main")
    assert git("--git-dir", str(remote), "show-ref", "--verify", "refs/heads/feat/my-feature",
               check=False).returncode != 0


def test_finishing_recipe_preserves_feature_when_target_push_is_rejected(git_workflow):
    work, remote, env, git = git_workflow
    feature = git("rev-parse", "HEAD").stdout.strip()
    git("switch", "-c", "upstream", "main")
    (work / "upstream").write_text("concurrent work\n")
    git("add", ".")
    git("commit", "-m", "concurrent work")
    git("push", "origin", "HEAD:main")
    git("switch", "feat/my-feature")
    result = run_finishing_recipe(work, env)
    assert result.returncode != 0
    assert git("--git-dir", str(remote), "rev-parse", "refs/heads/feat/my-feature").stdout.strip() == feature
    assert git("rev-parse", "refs/heads/feat/my-feature").stdout.strip() == feature


def test_finishing_recipe_preserves_remote_only_commits(git_workflow):
    work, remote, env, git = git_workflow
    git("switch", "-c", "collaborator", "feat/my-feature")
    (work / "collaborator").write_text("unmerged remote work\n")
    git("add", ".")
    git("commit", "-m", "collaborator work")
    collaborator = git("rev-parse", "HEAD").stdout.strip()
    git("push", "origin", "HEAD:feat/my-feature")
    git("switch", "feat/my-feature")
    original_main = git("--git-dir", str(remote), "rev-parse", "main").stdout.strip()
    result = run_finishing_recipe(work, env)
    assert result.returncode != 0
    assert git("--git-dir", str(remote), "rev-parse", "refs/heads/feat/my-feature").stdout.strip() == collaborator
    assert git("--git-dir", str(remote), "rev-parse", "main").stdout.strip() == original_main
    git("show-ref", "--verify", "refs/heads/feat/my-feature")


def test_finishing_recipe_rejects_remote_branch_changes_during_publication(git_workflow, tmp_path):
    work, remote, env, git = git_workflow
    git("switch", "-c", "collaborator", "feat/my-feature")
    (work / "collaborator").write_text("concurrent remote work\n")
    git("add", ".")
    git("commit", "-m", "collaborator work")
    collaborator = git("rev-parse", "HEAD").stdout.strip()
    # Put the object in the remote, but advance the feature ref only at publication.
    git("push", "origin", "HEAD:collaborator")
    git("switch", "feat/my-feature")
    original_main = git("--git-dir", str(remote), "rev-parse", "main").stdout.strip()
    real_git = shutil.which("git")
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "git"
    wrapper.write_text(
        f"#!{sys.executable}\n"
        "import os, subprocess, sys\n"
        f"git = {real_git!r}\n"
        "args = sys.argv[1:]\n"
        "if args and args[0] == 'push' and 'main' in args:\n"
        f"    subprocess.run([git, '--git-dir', {str(remote)!r}, 'update-ref',\n"
        f"                    'refs/heads/feat/my-feature', {collaborator!r}], check=True)\n"
        "os.execv(git, [git, *args])\n"
    )
    wrapper.chmod(0o755)
    result = run_finishing_recipe(work, {**env, "PATH": f"{wrapper_dir}{os.pathsep}{env['PATH']}"})
    assert result.returncode != 0
    assert git("--git-dir", str(remote), "rev-parse", "refs/heads/feat/my-feature").stdout.strip() == collaborator
    assert git("--git-dir", str(remote), "rev-parse", "main").stdout.strip() == original_main
    git("show-ref", "--verify", "refs/heads/feat/my-feature")


def test_ingestion_relationship_keys_preserve_distinct_claims():
    query = recipe("knowledge-graph-engineer", "### MERGE Ingestion", "python")
    properties = re.search(r"\[rel:RELATES \{([^}]+)\}\]", query)
    assert properties is not None
    fields = re.findall(r"\b\w+:\s*r\.(\w+)", properties[1])
    assert fields
    first = {"subject": "ServiceA", "object": "ServiceB", "type": "DEPENDS_ON",
             "source_sha": "same-source", "claim": "Dependency is required"}
    second = {**first, "claim": "Dependency is optional"}
    # Project the recipe's MERGE identity: preserve both claims, deduplicate replays.
    keys = {
        (row["subject"], row["object"], *(row[field] for field in fields))
        for row in (first, second, first, second)
    }
    assert len(keys) == 2


def test_deployment_recipe_keeps_service_selecting_ready_pods(tmp_path):
    workflow = yaml.safe_load(recipe("devops-automator", "### CI/CD Pipeline", "yaml"))
    command = workflow["jobs"]["deploy"]["steps"][0]["run"]
    command = command.replace("${{ github.sha }}", "test-sha")
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps({
        "pod_version": "blue", "service_version": "blue", "ready": True,
    }))
    kubectl = tmp_path / "kubectl"
    kubectl.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "path = Path(os.environ['CLUSTER_STATE'])\n"
        "state = json.loads(path.read_text())\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['set', 'image']:\n"
        "    state['image'] = args[3]\n"
        "elif args[:2] == ['rollout', 'status']:\n"
        "    assert state['ready']\n"
        "elif args[:2] == ['patch', 'svc']:\n"
        "    patch = json.loads(args[args.index('-p') + 1])\n"
        "    state['service_version'] = patch['spec']['selector']['version']\n"
        "else:\n"
        "    raise AssertionError(args)\n"
        "path.write_text(json.dumps(state))\n"
    )
    kubectl.chmod(0o755)
    result = subprocess.run(
        ["bash", "-c", command], cwd=tmp_path,
        env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
             "CLUSTER_STATE": str(state_path)},
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    state = json.loads(state_path.read_text())
    assert state["image"] == "app=registry/app:test-sha"
    assert state["ready"]
    assert state["service_version"] == state["pod_version"]
