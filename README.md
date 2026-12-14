# killall-skills

Workflow skills and an opt-in coding agent for Claude Code and Codex,
plus an opt-in completion plugin for Claude Code, Codex, and Pi.
Claude Code and Codex are the supported skill harnesses. Cursor and GitHub Copilot CLI catalogs are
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

### Self-improve completion hook

`self-improve` is a separate, opt-in plugin, not a skill or part of the
`killall-skills` bundle. For now it only runs a shared shell script that prints:

```text
[IMPROVE]: hook ok
```

After adding the marketplace above, install it with:

```text
# Claude Code
/plugin install self-improve@killallgit

# Codex
codex plugin add self-improve@killallgit
```

In Codex, use `/hooks` to review and trust the installed hook. Restart the
session after installation. Both hosts use `Stop`: it runs after the agent
finishes responding, not a guarantee that the overall task succeeded. Script
stdout is captured by the host's hook system; it is not necessarily displayed
as a chat message.

Pi uses a TypeScript extension (requires `agent_settled`, tested with Pi 1.10.0):

```sh
pi install git:github.com/killallgit/killall-skills
# Or from a local checkout:
pi install ./plugins/self-improve
```

Choose one Pi installation source, then `/reload` or start a new session.
The root Pi package exposes only this extension, not the skill bundle.
It runs after automatic retries and queued follow-ups settle, skips aborted
runs, and shows the script output as a UI notification (stderr in non-UI modes).
It does not call a model, change files, or request another agent turn.
The script requires `sh` on PATH.

New non-skill plugins live under `plugins/<name>/` with their own manifests,
hooks, scripts, and Pi entry points. Register Claude/Codex plugins in
`scripts/marketplace.config.json` under `plugins`; declare Pi entry points in
`package.json`. These are intentionally not added to best-effort host catalogs.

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

### Project instruction setup

The former `setup-agents-md` skill is now an on-demand script. From any Git
checkout, run:

```sh
/path/to/killall-skills/scripts/setup-agents-md.sh --agent claude
# Or: --agent codex
```

This starts the chosen coding CLI to reconcile root `AGENTS.md` and `CLAUDE.md`,
refresh the canonical managed block, and establish the `@AGENTS.md` import without
losing unique instructions. It uses the review workflow in
[docs/setup-agents-md.md](docs/setup-agents-md.md), not blind template replacement.
It requires an authenticated CLI and may incur model usage. Review its diff;
changes remain uncommitted. The block installer above remains available when
only a managed-block refresh is needed.

### Coding agent

Start a dedicated coding session from the checkout you want to change:

```sh
uv run --no-project --no-python-downloads --no-sync /path/to/killall-skills/scripts/coding-agent.py --agent claude 'Fix the failing pagination test'
uv run --no-project --no-python-downloads --no-sync /path/to/killall-skills/scripts/coding-agent.py --agent codex 'Fix the failing pagination test'
```

The launcher reads [templates/AGENTS.md](templates/AGENTS.md) fresh every time,
combines it with the thin [coding workflow](templates/coder.md), and supplies it
to the chosen CLI. Claude receives appended system instructions; Codex receives
the rules and task together in its initial prompt, without replacing developer
instructions from its configuration. Both retain the host's normal project-rule
loading. Missing or malformed canonical rules stop launch. Use `--print-context`
to inspect the injected instructions without starting a model session.

This is an explicit launcher, not another globally installed persona, skill, or
plugin hook. It does not update installed global agents or guarantee compliance
or persistence after context compaction; verify behavior through tests and
independent review. It replaces the need for the `make-the-change-easy` and
`parse-dont-validate` skills as separate catalog entries. Those detailed essays
are not injected automatically; canonical policy stays in one template.

## Skills

<!-- skills:start -->
| Skill | Invoked by | What it does |
| --- | --- | --- |
| `/architectural-review` | user only | Review a codebase's architecture. |
| `/catch-up` | user or model | Rebuild a human's lost context on the work in flight after reconciling the current checkout's dangling changes — commit what belongs to an open PR, discard what already landed, sync the branch — then summarize the state of play, decisions, live PRs and tickets, and the single next step. |
| `/clean-tree` | user only | Bring the current checkout onto origin's latest default branch while preserving local work, then concisely summarize any leftovers. |
| `/git-janitor` | user only | Clean up local Git, only when the user runs /git-janitor. |
| `/independent-review` | user or model | Get the current branch reviewed by someone who did not write it. |
| `/kustomize` | user or model | Kustomize conventions for writing or changing kustomization.yaml and the Kubernetes manifests in a kustomize layout, and the checks to run before applying them to a cluster. |
| `/lets-finish` | user or model | Land finished work. |
| `/wait-for-action` | user or model | Wait for observable GitHub PR activity to settle in one read-only call. |
<!-- skills:end -->

Each skill's `SKILL.md` documents how it works. `architectural-review` is retained
for comparison with an alternative; the other seven are the core workflow set.
The unused `end-session`, `session-eject`, and `restate` skills have been removed.
Users of individual removed plugins should uninstall them; updating the bundle
loads the reduced set.

## Development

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
Skills do not register hooks. Standalone hook plugins own their hook files
under `plugins/`; the generator only registers their marketplace entries.

Run the default tests:

```
uv run --python 3.12 --with pytest --with pyyaml pytest
```

`task test:install` runs the separate installation and release checks. Run
`npm ci --ignore-scripts` first with Node 24.15+; the harness checks also need
`claude`, `codex`, and `pi` on PATH. These checks validate Claude's marketplace,
install the Codex bundle and a single skill, install `self-improve` for all three
hosts using temporary configuration, exercise the Pi callback without a model,
and exercise release-it against disposable local Git repositories. Claude/Codex
installation tests export tracked distribution files only; stage new plugin files
before running them locally. They do not call models, use account credentials, publish to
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
