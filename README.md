# killall-skills

Workflow skills for coding agents, plus predefined agents for Claude Code,
Codex, and Pi. Each skill is documented in its own `SKILL.md` under
[skills/](skills/).

Claude Code and Codex are the supported harnesses. Cursor and GitHub Copilot CLI
are best-effort.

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

Cursor: run `/plugin marketplace add killallgit/killall-skills` in the agent chat,
then install from the Marketplace tab.

Any other host, through the skills CLI:

```
npx skills add killallgit/killall-skills
```

`killall-skills` installs every skill. To install one, use its name instead, such
as `git-janitor@killallgit`. Pick the bundle or individual skills, not both;
individual skills do not install the others they use.

### Agents

Plugins do not include the agents. From a local checkout, run:

```sh
./scripts/install-agents.sh
```

It asks whether to install globally or for the project in the current directory, so
run it by its full path from another project. The agents are links to this
checkout; keep it in place. Pi also needs a subagent extension, with
`agentScope` set to `project` or `both` to use a project's agents.

An agent's read-only instructions and tool list are not a security boundary. Use
a read-only session or a sandbox when writes must be prevented.

The agent prompts are adapted from
[Agency Agents](https://github.com/msitarzewski/agency-agents) under its
[MIT license](agent-definitions/LICENSE), copyright 2025 AgentLand Contributors.

## Development

Edit `skills/*/SKILL.md` and `agent-definitions/claude/`; the marketplace catalogs
and the Codex and Pi agents are generated from them.

```
task manifests       # after changing a skill's frontmatter
task agents          # after changing an agent
uv run --python 3.12 --with pytest --with pyyaml pytest
npm ci --ignore-scripts && task test:install   # needs claude and codex on PATH
```

Stage new skill files before `task test:install`; it installs only tracked files.

## Releases

Merging to `main` starts CI and a release. Only one release job publishes at a
time. It reuses the `manifests` and `installation` results from its own run and
publishes only if that checked commit is still the tip of `main`. Superseded
runs skip publication; the newer push runs its own checks and can publish all
changes since the last tag. If `main` moves during publication, the non-force,
atomic push rejects the version-bump commit and tag together.

The version comes from the squash commits' Conventional Commit types. Changes
that are neither features nor breaking changes get a patch bump. `task release`
retries a failed release. If only the GitHub Release is missing, run
`gh release create vX.Y.Z --verify-tag --generate-notes --title vX.Y.Z`.

### Merge queue

Until a queue is enabled, rebase onto the latest `main` when it moves, rerun
CI, then squash-merge. Before enforcing a queue, verify there is a protected
path for the release workflow to land its version-bump commit on `main`. It
currently pushes that commit directly with `GITHUB_TOKEN`; CI on the queued
merge does not cover the later version bump.

Once that release path is verified, create a repository ruleset targeting
`main` in **Settings → Rules → Rulesets**. Require the `manifests` and
`installation` checks from GitHub Actions and enable **Require merge queue**
with the squash merge method. Both checks already run on `merge_group`.
Publication runs only on `main` after a push or manual dispatch, never on a
queue candidate. See [GitHub’s merge queue setup guide](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue).
