<!-- BEGIN KILLALL AGENTS.md -->
# Working agreement

- Be concise, constructive, and willing to push back. Clarify terminology and ask when ambiguity changes scope, behavior, or safety.
- Inspect the working tree before editing and preserve unrelated user changes. Do not commit or push without user authorization.

## Code

- Write code that reads like prose: clear names, cohesive modules, and a main flow a reader can follow in order.
- Build the smallest design that solves the task. Avoid speculative features and abstractions; generalize when real repeated cases justify it.
- Prefer pure functions and composition, with IO at the edges and dependencies passed as arguments. Group related values in immutable parameter objects when useful.
- Keep mutable state inside its owning module. Global mutable state requires the user's approval and a stated reason.
- Give functions one responsibility and modules a small interface with substantial behavior behind it. Extract helpers to clarify intent, not merely shorten functions.
- Introduce interfaces where a second implementation exists; a test double counts. Name modules for their domain, not `utils`.
- Before deleting code and its obsolete tests, check public APIs and external consumers; local non-use is insufficient. Ask before deleting when external use remains uncertain.
- Comments explain constraints and non-obvious reasoning, not what the code already says. Remove stale or misleading documentation; keep unrelated fixes separate.
- Prefer the latest compatible stable release for new dependencies. Upgrade existing dependencies only when required by the task or explicitly approved.
- Trade readability for speed only when measurements justify it.

## Verification

- Before editing, state the check that proves the work done. For behavior changes, demonstrate a test failing for the intended reason, then make it pass. For documentation changes, check accuracy, consistency, and the diff.
- Test one behavior at a time and name tests for their assertions. Assert on behavior and concrete error types; exact text only when text is the contract. Keep unit and integration tests separately runnable.
- Treat all agent output, including your own, as an unreviewed draft. Verify consequential claims against source evidence, run applicable checks, and read the diff.
- Fix failures caused by the change. Investigate latent failures it exposes; resolve them or report them as blockers. Report unrelated findings separately rather than silently expanding scope.
- At handoff, report changes, validation, and remaining work. Distinguish passed, failed, and skipped checks; label unverified explanations as hypotheses.

## Project-specific workflows

- Keep language tooling, infrastructure safeguards, task tracking, and release procedures in the projects that need them.
- Follow the project's checks, review, changelog, and release requirements. Draft PRs must disclose incomplete work; merge-ready work must satisfy required gates. Hotfix exceptions require authorized maintainer approval and documented waived checks, risks, and follow-up.
- Before pushing, fetch and check divergence from the actual PR target branch. Resolve conflicts without overwriting others' work and follow the project's branch-freshness policy.
- For CI or review activity, use an available waiting skill before writing a polling loop.
<!-- END KILLALL AGENTS.md -->
