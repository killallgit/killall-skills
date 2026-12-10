#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf 'Usage: %s --agent claude|codex\n' "${0##*/}"
}

agent=''
while (($#)); do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --agent)
            if (($# < 2)) || [[ -n "$agent" ]]; then
                usage >&2; exit 2
            fi
            case "$2" in
                claude|codex) ;;
                *) usage >&2; exit 2 ;;
            esac
            agent=$2
            shift 2
            ;;
        *) usage >&2; exit 2 ;;
    esac
done
case "$agent" in
    claude|codex) ;;
    *) usage >&2; exit 2 ;;
esac

source_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
target_root=$(git rev-parse --show-toplevel) || exit 1
workflow="$source_root/docs/setup-agents-md.md"
template="$source_root/templates/AGENTS.md"
launcher="$source_root/scripts/coding-agent.py"
for input in "$workflow" "$template" "$launcher"; do
    if [[ ! -r "$input" ]]; then
        printf 'Required input unavailable: %s\n' "$input" >&2
        exit 1
    fi
done

task=$(printf 'Reconcile root AGENTS.md and CLAUDE.md in this target repository: %s\nCanonical local template (read only): %s\nFollow the complete workflow below. Do not install tools, write user configuration, commit, or push. Keep actions in the target root; source checkout inputs are read only.\n\n' "$target_root" "$template"
       cat -- "$workflow"
       printf '\nEnd of reconciliation workflow.\n')

cd -- "$target_root"
if command -v uv >/dev/null 2>&1; then
    exec uv run --no-project --no-python-downloads --no-sync "$launcher" --agent "$agent" "$task"
fi
printf 'uv unavailable; falling back to a local Python interpreter.\n' >&2
if [[ -x "$target_root/.venv/bin/python" ]]; then
    python="$target_root/.venv/bin/python"
else
    python=$(command -v python3) || exit 1
fi
exec "$python" "$launcher" --agent "$agent" "$task"
