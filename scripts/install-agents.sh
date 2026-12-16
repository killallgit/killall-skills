#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf '%s\n' \
        'Usage: install-agents.sh [--scope global|project]' \
        'Without --scope, asks whether to install globally or for this project.' \
        'Installs Claude Code, Codex, and Pi agents as symlinks to this checkout.'
}

fail() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

scope=
while (($#)); do
    case "$1" in
        --scope)
            (($# >= 2)) || fail 'Missing value for --scope'
            scope=$2
            shift 2
            ;;
        --help|-h) usage; exit 0 ;;
        *) fail "Unknown argument: $1" ;;
    esac
done

if [[ -z "$scope" ]]; then
    printf 'Install globally or for this project? [global/project]: '
    read -r scope || fail 'No scope selected; use --scope global or --scope project.'
fi
case "$scope" in
    global|project) ;;
    *) fail 'Choose global or project.' ;;
esac

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
if [[ "$scope" == global ]]; then
    claude_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/agents"
    codex_dir="${CODEX_HOME:-$HOME/.codex}/agents"
    pi_dir="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/agents"
else
    claude_dir="$PWD/.claude/agents"
    codex_dir="$PWD/.codex/agents"
    pi_dir="$PWD/.pi/agents"
fi

# Resolve existing directory aliases without creating installation directories.
resolve_directory() {
    local directory=$1 suffix='' part
    local parts=()
    while [[ ! -e "$directory" && ! -L "$directory" ]]; do
        suffix="$(basename -- "$directory")/$suffix"
        directory=$(dirname -- "$directory")
    done
    [[ -d "$directory" ]] || fail "Not a directory: $directory"
    directory=$(cd -- "$directory" && pwd -P)
    IFS=/ read -r -a parts <<< "${suffix}."
    for part in "${parts[@]}"; do
        case "$part" in
            ''|.) ;;
            ..) directory=$(dirname -- "$directory") ;;
            *) directory="${directory%/}/$part" ;;
        esac
    done
    printf '%s\n' "$directory"
}
claude_dir=$(resolve_directory "$claude_dir")
codex_dir=$(resolve_directory "$codex_dir")
pi_dir=$(resolve_directory "$pi_dir")
[[ "$claude_dir" != "$codex_dir" && "$claude_dir" != "$pi_dir" && "$codex_dir" != "$pi_dir" ]] \
    || fail 'Each host must have a separate agents directory.'

sources=()
targets=()
add_agents() {
    local host=$1 directory=$2 extension=$3 source
    local files=("$root/agent-definitions/$host/"*"$extension")
    [[ -f "${files[0]}" ]] || fail "No agent definitions for $host in $root/agent-definitions"
    for source in "${files[@]}"; do
        sources+=("$source")
        targets+=("$directory/$(basename -- "$source")")
    done
}
add_agents claude "$claude_dir" .md
add_agents codex "$codex_dir" .toml
add_agents pi "$pi_dir" .md

# Validate every destination before replacing even an identical installed copy.
for index in "${!sources[@]}"; do
    source=${sources[$index]}
    target=${targets[$index]}
    if [[ -e "$target" || -L "$target" ]]; then
        if [[ "$target" -ef "$source" ]]; then
            continue
        fi
        if [[ -f "$target" && ! -L "$target" ]] && cmp -s -- "$source" "$target"; then
            continue
        fi
        fail "Refusing to replace $target; move it aside and rerun."
    fi
done

for index in "${!sources[@]}"; do
    source=${sources[$index]}
    target=${targets[$index]}
    # A linked destination directory can expose the source file itself.
    if [[ "$target" -ef "$source" ]]; then
        continue
    fi
    mkdir -p -- "$(dirname -- "$target")"
    # Preflight permits only identical regular files here, never unrelated links.
    [[ ! -f "$target" ]] || rm -- "$target"
    ln -s -- "$source" "$target"
done
printf 'Agents linked for %s installation:\n  %s\n  %s\n  %s\n' \
    "$scope" "$claude_dir" "$codex_dir" "$pi_dir"
