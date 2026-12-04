#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf '%s\n' \
        'Usage: install-hooks.sh [--agent claude|codex|all] [--scope global|project]' \
        'Defaults: --agent all --scope global. --agent also accepts claude,codex.' \
        'Global: CLAUDE_CONFIG_DIR and CODEX_HOME (defaulting to ~/.claude and ~/.codex).' \
        'Unset or empty overrides default to ~/.claude and ~/.codex, respectively.' \
        'Project: .claude and .codex in the current directory.'
}

fail() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

agent=all
scope=global
while (($#)); do
    case "$1" in
        --agent|--scope)
            (($# >= 2)) || fail "Missing value for $1"
            case "$1" in
                --agent) agent=$2 ;;
                --scope) scope=$2 ;;
            esac
            shift 2
            ;;
        --help|-h) usage; exit 0 ;;
        *) fail "Unknown argument: $1" ;;
    esac
done

case "$agent" in
    claude|codex|all|claude,codex|codex,claude) ;;
    *) fail "Invalid agent: $agent (expected claude, codex, or all)" ;;
esac
case "$scope" in
    global|project) ;;
    *) fail "Invalid scope: $scope (expected global or project)" ;;
esac

command -v python3 >/dev/null || fail "python3 is required"

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
hook_source="$script_dir/../hooks/task_lint.py"
[[ -f "$hook_source" ]] || fail "Hook script not found: $hook_source"

python3 - "$agent" "$scope" "$hook_source" <<'PY'
import json
import os
from pathlib import Path
import shlex
import shutil
import sys

agent_arg, scope, hook_source_str = sys.argv[1:4]
hook_source = Path(hook_source_str)
hook_filename = "task_lint.py"

selected = []
if agent_arg != "codex":
    selected.append("claude")
if agent_arg != "claude":
    selected.append("codex")


def build_targets():
    home = Path.home()
    cwd = Path.cwd()
    targets = []
    for name in selected:
        if name == "claude":
            override = os.environ.get("CLAUDE_CONFIG_DIR", "")
            if scope == "global":
                base = Path(override).expanduser().resolve() if override else home / ".claude"
                script_dest = base / "hooks" / hook_filename
                command = (
                    f"python3 {shlex.quote(str(script_dest))}"
                    if override
                    else f'python3 "$HOME/.claude/hooks/{hook_filename}"'
                )
            else:
                base = cwd / ".claude"
                script_dest = base / "hooks" / hook_filename
                command = f'python3 "${{CLAUDE_PROJECT_DIR}}/.claude/hooks/{hook_filename}"'
            targets.append({
                "agent": "claude",
                "script_dest": script_dest,
                "config_path": base / "settings.json",
                "matcher": "Edit|Write|MultiEdit",
                "command": command,
            })
        else:
            override = os.environ.get("CODEX_HOME", "")
            if scope == "global":
                base = Path(override).expanduser().resolve() if override else home / ".codex"
                script_dest = base / "hooks" / hook_filename
                command = (
                    f"python3 {shlex.quote(str(script_dest))}"
                    if override
                    else f'python3 "$HOME/.codex/hooks/{hook_filename}"'
                )
            else:
                base = cwd / ".codex"
                script_dest = base / "hooks" / hook_filename
                command = (
                    'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)'
                    f'/.codex/hooks/{hook_filename}"'
                )
            targets.append({
                "agent": "codex",
                "script_dest": script_dest,
                "config_path": base / "hooks.json",
                "matcher": "apply_patch|Edit|Write",
                "command": command,
            })
    return targets


def is_managed_hook(handler: object) -> bool:
    if not isinstance(handler, dict) or handler.get("type") != "command":
        return False
    command = handler.get("command")
    return isinstance(command, str) and f"/hooks/{hook_filename}" in command


def load_and_validate(config_path: Path) -> dict:
    if not config_path.exists():
        return {}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {config_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {config_path}")
    hooks = data.get("hooks")
    if hooks is not None:
        if not isinstance(hooks, dict):
            raise ValueError(f"Expected 'hooks' to be an object in {config_path}")
        post_tool_use = hooks.get("PostToolUse")
        if post_tool_use is not None:
            if not isinstance(post_tool_use, list):
                raise ValueError(f"Expected 'hooks.PostToolUse' to be a list in {config_path}")
            for group in post_tool_use:
                if not isinstance(group, dict):
                    raise ValueError(f"Expected each 'hooks.PostToolUse' entry to be an object in {config_path}")
                group_hooks = group.get("hooks")
                if group_hooks is not None and not isinstance(group_hooks, list):
                    raise ValueError(f"Expected 'hooks' inside PostToolUse entry to be a list in {config_path}")
    return data


def merge_hook(data: dict, matcher: str, command: str) -> dict:
    hooks = data.setdefault("hooks", {})
    post_tool_use = hooks.setdefault("PostToolUse", [])
    desired_handler = {"type": "command", "command": command}

    updated = False
    cleaned_groups = []
    for group in post_tool_use:
        group_hooks = list(group.get("hooks") or [])
        managed_indices = [i for i, h in enumerate(group_hooks) if is_managed_hook(h)]
        if not managed_indices:
            cleaned_groups.append(group)
            continue

        remaining = [h for i, h in enumerate(group_hooks) if i not in managed_indices]
        if not remaining and not updated:
            cleaned_groups.append({**group, "matcher": matcher, "hooks": [desired_handler]})
            updated = True
        elif remaining and group.get("matcher") == matcher and not updated:
            insert_at = managed_indices[0]
            remaining.insert(insert_at, desired_handler)
            cleaned_groups.append({**group, "hooks": remaining})
            updated = True
        elif remaining:
            cleaned_groups.append({**group, "hooks": remaining})

    if not updated:
        cleaned_groups.append({"matcher": matcher, "hooks": [desired_handler]})

    hooks["PostToolUse"] = cleaned_groups
    return data


targets = build_targets()
# Validate every destination before modifying any files.
prepared = []
try:
    for target in targets:
        data = load_and_validate(target["config_path"])
        merged = merge_hook(data, target["matcher"], target["command"])
        prepared.append((target, merged))
except ValueError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    sys.exit(1)

for target, merged in prepared:
    script_dest = target["script_dest"]
    config_path = target["config_path"]
    script_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(hook_source, script_dest)
    script_dest.chmod(0o755)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    print(f"Installed {script_dest}")
    print(f"Updated {config_path}")
PY
