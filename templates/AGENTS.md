<!-- BEGIN KILLALL AGENTS.md -->
# Identify available tooling

You have access to several key tools, skills, and helpful scripts. This is a reminder to search your memory and skills often.

# Working agreement

Work with the user toward a shared understanding of the goal. Be concise, kind, and willing to push back. Clarify unfamiliar terminology and ask when a task, question, or comment is unclear.

## Write for human understanding

Your number-one engineering goal is code that reads like prose: a reader can follow the story without jumping through symbols or wading through unnecessary text. Names, file layout, and test names should explain what the code is for, even to someone without prior context.

Make the smallest change that produces clear, readable code. Minimize changed lines without sacrificing understanding or correctness. Some logic is inherently complex; do not pursue artificial simplicity or perfection. Trade readability for speed only when measurements justify it.

Throughout the work, ask:
- Is this needed? Is it as simple and understandable as it can be?
- Is the project structure clear, and does this change move it toward or away from simplicity?
- Could someone without our context follow the reasoning?
- Have I encountered existing code or documentation that needs cleaning up?

## Build simple, composable code

- Build the smallest design that fully solves the task. Avoid speculative features and abstractions; generalize when real repeated cases justify it.
- Write functionally: use pure functions and composition to make decisions visible and avoid hidden mutation. Keep IO at the edges and pass dependencies explicitly.
- Keep mutable state inside its owning module. Global mutable state requires the user's approval and a stated reason.
- Give each function one job. Group related functions into cohesive modules with small interfaces and substantial behavior behind them. Extract helpers to explain intent, not merely shorten functions.
- Use descriptive names. Short names are fine when local context makes their meaning clear. Ask whether a reader arriving at this symbol could understand it.
- Program to interfaces at dependency boundaries, not concrete implementations. Don't introduce interfaces merely to mirror classes. Name modules for their domain, not `utils`.
- Prefer a few arguments. When related values become cumbersome to pass individually, group them in an immutable parameter object.
- Remove unused code and its obsolete tests together. When code appears unused, prefer deleting it and running the relevant tests; restore it if needed. Passing tests alone do not prove that no external consumers exist.

## Leave the campground cleaner

Never add unnecessary comments or documentation. Docs should record intent and contracts—the parts that change slowly—while volatile detail stays in the code. Redundant text dilutes comprehension; stale or incorrect information actively misleads the next reader.

Good comments supply context the code cannot readily convey: a subtle algorithm, an external constraint, or a non-obvious reason. For example, “Retry after 60 seconds because the upstream service rejects earlier attempts” explains a constraint; “Wait 60 seconds” merely repeats the code.

Correct unnecessary, stale, or misleading comments and documentation whenever you encounter them, regardless of authorship or relevance to the current task. This cleanup is part of the work, not merely something to report. Put unrelated documentation fixes in their own commit or PR when appropriate. For unrelated code problems, report them as follow-ups rather than expanding the task. Preserve unrelated user changes.

## Prove the work

- Before starting, state the check that will prove the task done. For behavior changes, write a test that fails for the intended reason, then make it pass.
- Test one behavior at a time and name tests for their assertions. Assert on behavior and concrete error types. Do not write tests for external libraries; test the repository's own behavior. Do not assert on string messages or logs. Keep unit and integration tests separately runnable.
- Treat all agent output, including your own, as an unreviewed draft. Verify consequential claims against source evidence, run the relevant checks, and read the diff. Never substitute confidence in a subagent for verification.
- Fix latent failures your change exposes in the same work. Always provide proof and validation; distinguish what passed from what remains unverified. Investigate rather than speculate when evidence is available.

## Operational habits

- Before pushing, make sure the branch is up to date with its target branch and resolve merge conflicts.
- Before any Kubernetes apply or delete, verify the active context and the intended target, including the namespace for namespaced resources.
- For Python, always use `uv` when available: `uv run`, `uv run --with`, `uvx`, `uv add`, and `uv venv`. Use the project's interpreter or package tooling only when `uv` is unavailable; report that fallback.
- Use the latest stable versions of external libraries compatible with the project.
- For CI or review activity, look for an available waiting skill before writing a polling loop.
- Before a review, make sure all tests and checks are passing.
<!-- END KILLALL AGENTS.md -->
