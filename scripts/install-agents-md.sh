#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf '%s\n' \
        'Usage: install-agents-md.sh [--agent claude|codex|all] [--scope global|project]' \
        'Defaults: --agent all --scope global. --agent also accepts claude,codex.' \
        'Global: CLAUDE_CONFIG_DIR/CLAUDE.md and CODEX_HOME/AGENTS.md.' \
        'Unset or empty overrides default to ~/.claude and ~/.codex, respectively.' \
        'Project: CLAUDE.md and AGENTS.md in the current directory.'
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

targets=()
if [[ "$scope" == global ]]; then
    claude_target="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/CLAUDE.md"
    codex_target="${CODEX_HOME:-$HOME/.codex}/AGENTS.md"
else
    claude_target="$PWD/CLAUDE.md"
    codex_target="$PWD/AGENTS.md"
fi
[[ "$agent" == codex ]] || targets+=("$claude_target")
[[ "$agent" == claude ]] || targets+=("$codex_target")

begin='<!-- BEGIN KILLALL AGENTS.md -->'
end='<!-- END KILLALL AGENTS.md -->'
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
template="$script_dir/../templates/AGENTS.md"

validate_markers() {
    awk -v begin="$begin" -v end="$end" -v required="$2" '
        $0 == begin { count++; if (inside || count > 1) invalid = 1; inside = 1 }
        $0 == end { if (!inside) invalid = 1; inside = 0 }
        END { exit (invalid || inside || (required && count != 1)) }
    ' "$1" || fail "Missing, duplicate, or unbalanced markers in $1"
}

validate_markers "$template" 1
# Check every destination before changing any of them.
for target in "${targets[@]}"; do
    [[ ! -e "$target" ]] || validate_markers "$target" 0
done

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
awk -v begin="$begin" -v end="$end" '
    $0 == begin { inside = 1 }
    inside { print }
    $0 == end { inside = 0 }
' "$template" > "$work/block"

for target in "${targets[@]}"; do
    source=$target
    [[ -e "$source" ]] || source=/dev/null
    awk -v begin="$begin" -v end="$end" -v block="$work/block" '
        BEGIN {
            while ((getline line < block) > 0) content = content line ORS
            close(block)
        }
        $0 == begin { printf "%s", content; inside = 1; found = 1; next }
        $0 == end { inside = 0; next }
        !inside { print }
        END {
            if (!found) {
                if (NR) print ""
                printf "%s", content
            }
        }
    ' "$source" > "$work/output"
    mkdir -p -- "$(dirname -- "$target")"
    cat "$work/output" > "$target"
    printf 'Installed %s\n' "$target"
done
