# killall-skills

Workflow skills for coding agents, plus predefined agents for Claude Code,
Codex, and Pi.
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

Claude Code runs a skill as `/name`; Codex runs it as `$name`; Pi uses
`/skill:name` when the skill is installed in its skill directories.

### Manual session review

`self-improve` is a manual-only skill, included in the bundle or available
individually. Run `/self-improve` in Claude Code, `$self-improve` in Codex, or
`/skill:self-improve` in Pi. It reviews visible session activity for preventable
friction in used skills, failed commands, repeated work, and user corrections.

It recommends at most three evidence-backed improvements, ignoring expected
failures and previously addressed findings. A `Reviewed through` receipt in the
response is the next invocation's checkpoint. Missing history limits coverage;
there is no persistent log, background capture, or automatic review. It does not
apply recommendations or save memories.

For local Pi testing, link `skills/self-improve` into
`${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/skills/self-improve`, then `/reload`.
This is a skill, not a Pi extension package.

The experimental hook plugin has been removed. If you installed it, uninstall
that version before installing the skill, then reload or restart the host.
For Pi, use `pi list` and `pi remove <source>` with the diagnostic package's listed
source. Removing repository files alone does not unload an active extension.

### Agents

The 24 predefined engineering agents live in
[agent-definitions/](agent-definitions/), outside Claude's automatically
loaded plugin-root `agents/` directory.
From a local checkout, run:

```sh
./scripts/install-agents.sh
```

The script asks **“Install globally or for this project?”** and symlinks the
Claude Code, Codex, and Pi definitions into their respective agent directories:

| Host | Global directory | Project directory |
| --- | --- | --- |
| Claude Code | `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/agents` | `.claude/agents` |
| Codex | `${CODEX_HOME:-$HOME/.codex}/agents` | `.codex/agents` |
| Pi | `${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/agents` | `.pi/agents` |

Unset or empty overrides use the defaults. Project installation uses the current
working directory and ignores global overrides. To install into another project,
run `/path/to/killall-skills/scripts/install-agents.sh` from that directory.
Use `--scope global` or `--scope project` to skip the question.

Identical installed copies become symlinks; differing files or unrelated links
stop installation before any agents are changed. Unrelated files are left alone.
Keep this checkout in place: the links point here and edits take effect without
reinstalling. Rerun after adding agents; restart the host session to reload them.
Plugin installation does not install these agents or alter `AGENTS.md`/`CLAUDE.md`.
Pi requires a subagent extension that reads these directories; project agents
must be enabled with `agentScope: "project"` or `"both"`.

#### Maintaining agents

Edit prompts and metadata in `agent-definitions/claude/`, the canonical source.
Run `task agents` (or `uv run --python 3.12 scripts/generate_agents.py`) and commit
both the source and generated Codex/Pi files. CI checks for drift with `--check`.
Host mappings live in `scripts/generate_agents.py`: Codex gets mapped models,
reasoning effort, and requested read-only sandbox metadata for agents without
edit/write tools. Pi gets mapped local tools and inherits the session model.
Web tools have no Pi mapping. Generated directories and installation paths stay
unchanged.
When removing a canonical agent, also remove its generated Codex/Pi files; the
generator reports obsolete files rather than deleting them automatically.
Remove installed symlinks for deleted agents manually. If an installed regular
copy differs, reconcile it or move it aside before rerunning the installer.

#### Attribution and permission boundaries

The engineering prompts are adapted from
[Agency Agents](https://github.com/msitarzewski/agency-agents), under its
[MIT license](agent-definitions/LICENSE), copyright 2025 AgentLand Contributors.
Keep the copyright and permission notice when redistributing the prompts.

Read-only instructions and tool lists are not security boundaries: Bash can
still write files. Codex 0.170.0, pinned in CI, inherits the parent session's
sandbox instead of applying `sandbox_mode` from agent role files. Use an enforced
read-only parent session or an external sandbox when writes must be prevented,
and verify effective permissions in the host you run. Installer tests do not
exercise agent runtime behavior.

## Skills

<!-- skills:start -->
| Skill | Invoked by | What it does |
| --- | --- | --- |
| `/architectural-review` | user only | Review a codebase's architecture. |
| `/catch-up` | user or model | Rebuild a human's lost context on the work in flight after reconciling the current checkout's dangling changes and pruning disposable linked worktrees — commit what belongs to an open PR, discard what already landed, sync the branch, keep active or uncertain work — then summarize the state of play, decisions, live PRs and tickets, and the single next step. |
| `/clean-tree` | user only | Bring the current checkout onto origin's latest default branch while preserving local work, then concisely summarize any leftovers. |
| `/git-janitor` | user only | Clean up local Git, only when the user runs /git-janitor. |
| `/independent-review` | user or model | Get the current branch reviewed by someone who did not write it. |
| `/kustomize` | user or model | Kustomize conventions for writing or changing kustomization.yaml and the Kubernetes manifests in a kustomize layout, and the checks to run before applying them to a cluster. |
| `/lets-finish` | user or model | Land finished work. |
| `/logseq` | user or model | Read and write Logseq graphs. |
| `/rust-app` | model only | House defaults for Rust applications - project layout, dependency injection, clap arguments, config files, env vars, .env and secrets, logging, errors, tests, and clean shutdown. |
| `/self-improve` | user only | Review this session for evidence-backed workflow improvements, only when the user explicitly requests self-improve. |
| `/wait-for-action` | user or model | Wait for observable GitHub PR activity to settle in one read-only call. |
<!-- skills:end -->

Each skill's `SKILL.md` documents how it works. `architectural-review` is retained
for comparison with an alternative; `self-improve` is a manual session-review
experiment alongside the core workflow skills. `logseq` reads and writes Logseq
database graphs through the installed Logseq CLI, preserving outline structure
and verifying changes by reading them back.
The unused `end-session`, `session-eject`, and `restate` skills have been removed.
Users of individual removed plugins should uninstall them; updating the bundle
loads the reduced set.

Use `/git-janitor audit-only` to inspect without removing anything. If a command
name collides with another plugin's, use the plugin-qualified form, e.g.
`/killall-skills:git-janitor`.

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
Skills do not register hooks.

Run the default tests:

```
uv run --python 3.12 --with pytest --with pyyaml pytest
```

`task test:install` runs the separate installation and release checks. Run
`npm ci --ignore-scripts` first with Node 24.15+; the harness checks also need
`claude` and `codex` on PATH. These checks validate Claude's marketplace,
install the Codex bundle and individual skills, verify the manual `self-improve`
skill installs without hooks, and exercise release-it against disposable local
Git repositories. Installation tests use temporary configuration and export
tracked distribution files only; stage new skill files before running them
locally. They do not call models, use account credentials, publish to GitHub/npm,
or evaluate skill behavior. Pi, Cursor, and Copilot runtime behavior is not
covered. CI runs both suites.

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
