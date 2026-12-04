# killall-skills

Workflow and coding-principle skills for Claude Code and Codex.
These are the supported harnesses. Cursor and GitHub Copilot CLI catalogs are
provided on a best-effort basis; their installation and runtime behavior are
not covered by our harness checks.

## Install

Claude Code:

```
/plugin marketplace add killallgit/killall-skills
/plugin install killall-skills@killallgit
```

Codex:

```
codex plugin marketplace add killallgit/killall-skills
codex plugin add killall-skills@killallgit
```

GitHub Copilot CLI:

```
copilot plugin marketplace add killallgit/killall-skills
copilot plugin install killall-skills@killallgit
```

Cursor, from the agent chat:

```
/plugin marketplace add killallgit/killall-skills
```

Then install `killall-skills` from the Marketplace tab. The Cursor CLI can add
the marketplace with `cursor-agent plugin marketplace add`, and the install
step stays in that tab.

`killall-skills` installs every skill. To install one, use its name instead,
for example `git-janitor@killallgit`. Pick either the bundle or individual
skills, not both. Individual plugins do not install sibling dependencies.
`independent-review` can use a fresh reviewer without `wait-for-action`;
`lets-finish` needs `independent-review` whenever review is required, unless
explicitly waived by the user. Install the bundle to include both.

Any host, skills only, through the skills CLI:

```
npx skills add killallgit/killall-skills
```

Claude Code runs a skill as `/name`; Codex runs it as `$name`.

### Shared agent instructions

Copy [templates/AGENTS.md](templates/AGENTS.md) directly, read it
[raw](https://raw.githubusercontent.com/killallgit/killall-skills/main/templates/AGENTS.md),
or run the installer from a local checkout:

```sh
./scripts/install-agents-md.sh                           # Global, both agents
./scripts/install-agents-md.sh --agent codex             # Global, Codex only
/path/to/killall-skills/scripts/install-agents-md.sh --scope project --agent all
```

`--agent` accepts `claude`, `codex`, `all`, or `claude,codex`; `--scope` accepts
`global` (default) or `project`. Global installation targets
`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/CLAUDE.md` and
`${CODEX_HOME:-$HOME/.codex}/AGENTS.md`: unset or empty overrides use the default
home directories. Project installation ignores these overrides and targets
`CLAUDE.md` and `AGENTS.md` in the current directory.

The installer replaces only the block between `<!-- BEGIN KILLALL AGENTS.md -->`
and `<!-- END KILLALL AGENTS.md -->`, appending it if absent. Keep local rules
outside that block. Duplicate or unbalanced markers stop installation before
any destinations are changed. Installation is explicit; plugin installation
does not install these instructions.

### Hooks

Install the `PostToolUse` lint hook ([hooks/task_lint.py](hooks/task_lint.py))
for Claude Code and Codex:

```sh
./scripts/install-hooks.sh                               # Global, both agents
./scripts/install-hooks.sh --agent codex                 # Global, Codex only
/path/to/killall-skills/scripts/install-hooks.sh --scope project --agent all
```

`--agent` accepts `claude`, `codex`, `all`, or `claude,codex`; `--scope` accepts
`global` (default) or `project`. Global installation copies `task_lint.py` and
merges the `PostToolUse` entry into `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json`
and `${CODEX_HOME:-$HOME/.codex}/hooks.json`. Project installation ignores those
overrides and targets `.claude/` and `.codex/` in the current directory. In
Codex, review and trust the hook via `/hooks` after installing or updating it.

After file edits (`Edit`/`Write`/`MultiEdit` in Claude Code, `apply_patch` in
Codex), `task_lint.py` checks whether a `lint` task exists in the project's
`Taskfile`. If `task` or `task lint` is unavailable, it exits `0` silently.
Otherwise it runs `task lint -- <filepath>` and exits `2` with the linter output
on `stderr` when linting fails.

## Skills

<!-- skills:start -->
| Skill | Invoked by | What it does |
| --- | --- | --- |
| `/architectural-review` | user only | Review a codebase's architecture. |
| `/catch-up` | user or model | Rebuild a human's lost context on the work in flight after reconciling the current checkout's dangling changes — commit what belongs to an open PR, discard what already landed, sync the branch — then summarize the state of play, decisions, live PRs and tickets, and the single next step. |
| `/clean-tree` | user only | Bring the current checkout onto origin's latest default branch while preserving local work, then concisely summarize any leftovers. |
| `/end-session` | user only | Bring this session's branch up to date, land or discard its work, and archive the session. |
| `/git-janitor` | user only | Clean up local Git, only when the user runs /git-janitor. |
| `/house-rules` | user or model | House rules for writing, changing, or reviewing code — simplicity, deletion, naming, comments, tests, verification. |
| `/independent-review` | user or model | Get the current branch reviewed by someone who did not write it. |
| `/kustomize` | user or model | Kustomize conventions for writing or changing kustomization.yaml and the Kubernetes manifests in a kustomize layout, and the checks to run before applying them to a cluster. |
| `/lets-finish` | user or model | Land finished work. |
| `/make-the-change-easy` | user or model | A change fights the existing code — it needs edits scattered across many places, a flag threaded through, or a special case wedged in. |
| `/parse-dont-validate` | user or model | Input crosses a trust boundary — CLI args, HTTP bodies, files, env vars, config. |
| `/restate` | user only | Restate the request and scope before acting, then wait for approval |
| `/session-eject` | user only | Save all work before usage runs out — commit, push, update or open draft PRs, and stop. |
| `/setup-agents-md` | user or model | Set up and review root AGENTS.md and CLAUDE.md. |
| `/smell-to-refactoring` | user or model | Reviewing a diff, or code that feels wrong without an obvious reason. |
| `/wait-for-action` | user or model | Wait for observable GitHub PR activity to settle in one read-only call. |
<!-- skills:end -->

Each skill's `SKILL.md` documents how it works.

The coding-principle skills (`house-rules`, `parse-dont-validate`,
`make-the-change-easy`, and `smell-to-refactoring`) were consolidated from
`killall-craft`. Install the bundle for cross-skill routing; installing
`house-rules` alone does not install the principle skills it names.

## Development

Craft's [baseline evaluations](evals/craft/README.md) compare explicitly loaded
skills against no-skill runs. See the [initial findings](evals/craft/BASELINE.md)
for measured outcomes and limitations.

`task manifests` regenerates the marketplace catalogs
(`.claude-plugin/`, `.cursor-plugin/`, `.github/plugin/`) and the skills table
above from each skill's `SKILL.md` frontmatter and
`scripts/marketplace.config.json`. Run it after adding, renaming, or
changing the description or invocation policy of a skill. It also derives
Codex's `policy.allow_implicit_invocation` from `disable-model-invocation`,
preserving other `agents/openai.yaml` metadata, and removes obsolete generated
Cursor manifests after a skill is renamed or deleted. Cleanup uses the previous
catalog to identify owned files; modified or symlinked obsolete manifests require
manual resolution. Unregistered manifests are left alone. CI fails on stale or
obsolete generated files. Edit invocation policy in `SKILL.md`, not in the
Codex policy field.

The bundle is listed last so the skills CLI groups all skills under
`Killall Skills` instead of repeating each skill name as a group heading.
Marketplace hook generation is no longer supported; no current skill uses it.

Run the default tests:

```
uv run --python 3.12 --with pytest --with pyyaml pytest
```

`task test:install` runs the separate installation and release checks. Run
`npm ci --ignore-scripts` first with Node 24.15+; the harness checks also need
`claude` and `codex` on PATH. These checks validate Claude's marketplace,
install the Codex bundle and a single plugin using temporary configuration and
tracked distribution files only, and exercise release-it against disposable local
Git repositories. They do not call models, use account credentials, publish to
GitHub/npm, or exercise skill workflows. CI runs both suites.

## Releases

Every push to `main` from a merge releases automatically after both CI jobs
pass. [release-it](https://github.com/release-it/release-it) determines the next
version from Conventional Commits: `feat:` bumps minor, `fix:` bumps patch, and
`!` or a `BREAKING CHANGE:` footer bumps major. Docs, chores, and non-conventional
commits fall back to patch, so they release too. Preserve the appropriate title
and breaking-change footer when squash-merging a PR.

The release updates `scripts/marketplace.config.json`, regenerates catalogs,
updates `CHANGELOG.md`, commits `chore: release vX.Y.Z`, atomically pushes that
commit and its tag, and creates a GitHub Release. Nothing is published to npm.
The release job queues publishing runs rather than replacing pending runs and
does not run on PRs. Each queued run checks out current `main` and re-runs both
suites before publishing, so closely spaced merges do not fail merely because
an earlier release advanced the branch. Each run makes a release; consecutive
releases can contain the same skill changes plus their version metadata.
GitHub Actions allows up to 100 pending runs in a concurrency group.
The bot uses `GITHUB_TOKEN`, whose pushes do not trigger another workflow run.

The workflow uses the built-in `GITHUB_TOKEN` with `contents: write`; no extra
secret is required. If branch rules are added, they must permit this bot's release
commit or publishing will fail safely. A concurrent push to `main` can also
reject the release push; it never force-pushes or publishes an unvalidated head.
The publishing checkout enables `.github/release-hooks/pre-push` to forbid tag
deletions, preventing release-it's failed-push rollback from removing another
publisher's tag.

To retry against the latest `main`, use `task release` (requires authenticated
`gh`), or run the **checks and release** workflow manually on `main`. The publishing job always revalidates current `main`, including on a retry.
If the tag was pushed but GitHub Release creation failed, repair that same tag
with `gh release create vX.Y.Z --verify-tag --generate-notes --title vX.Y.Z`
rather than bumping again. Normal releases need no manual version edit or command.

## Agents

Agent definitions and project setup live in [killall-agents](https://github.com/killallgit/killall-agents).
For a git-janitor run in a separate context, mention
`@agent-killall-agents:git-janitor` in Claude Code with the repository path.
That needs the agents plugin.

Add `audit-only` (`/git-janitor audit-only`) to inspect without removing anything.
If a command name collides with another plugin's, use the plugin-qualified form, e.g. `/killall-skills:git-janitor`.
