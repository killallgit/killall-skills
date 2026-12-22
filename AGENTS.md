# Rules

- Killall skills is a public skills and plugin repository. Do not publish personal or work-related information.
- End each claim based on retrieved information with a short italic source tag, e.g. `*(agentmemory)*`, `*(beads: id)*`, or `*(docs/file.md)*`. Leave user-provided facts untagged. If a strict output schema cannot accommodate citations, preserve the schema.
- When adding a stop to a skill, say what the agent can fix itself and what it can't. Then walk through the default run on each supported platform and confirm it can still finish.

# Supported tools
- Claude Code and Codex are supported; CI checks marketplace acceptance/installation.
- Pi can load manual skills and the supplied agent definitions; no Pi runtime checks.
- Cursor and GitHub Copilot CLI catalogs are best-effort, without harness runtime checks.
