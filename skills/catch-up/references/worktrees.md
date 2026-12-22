# Basic worktree pruning

Inspect linked worktrees, decide what still serves a purpose, and remove only
landed or clearly disposable work. Catch-up authorizes these local removals
without a prompt for each one. Keep active or uncertain work and explain the
reason; ask only when a human decision is needed to proceed.

## 1. Inventory

Resolve the running checkout with `git rev-parse --show-toplevel` and record
`git worktree list --porcelain`. Stay within this repository. Preserve the
running checkout, the main worktree, any worktree on the default branch, and
locked worktrees. Keep local branches; branch cleanup belongs to `git-janitor`.

Worktrees belong at `.claude/worktrees/<branch-slug>` under the main checkout.
Report any linked worktree elsewhere in the **Reconciled** section, and when
it is kept, say where it would move with `git worktree move`.

Use the freshly fetched `origin/<default>` from reconciliation. If that step
was skipped, fetch and resolve the default as described in
[reconcile.md](reconcile.md) before judging whether work landed. If the fetch
or default resolution fails, report the blocker and skip removals.

For each other worktree, inspect its HEAD, branch or detached state,
`git status --porcelain=v1 --untracked-files=all`, staged and unstaged diffs,
untracked files, and ignored files that removal would erase. Read enough of
the actual content to understand its purpose. Preserve worktrees with an
in-progress Git operation or contents you cannot inspect.

Compare commits with the default and configured upstream, recording unpublished
work separately. Missing upstream means unpublished status unknown. Look up
any branch's PR with `gh pr list --state all --head <branch>` when available
(Forgejo or Gitea: `tea pulls ls --login <login> --repo <owner>/<repo> --state
all --limit 50 --page <N> --output json --fields index,state,head`, paged until
empty and matched on `head` (the branch, or ending in `:<branch>`); then
`tea api --include --login <login> --repo <owner>/<repo>
'/repos/{owner}/{repo}/pulls/<n>'` must return 2xx with `head.repo.full_name`
naming the repository of the branch's own remote, else the PR state is unknown);
a failed lookup is unknown, not evidence that no PR exists.

## 2. Decide by purpose and evidence

Choose one outcome per worktree:

- **Remove — landed:** all relevant work is already on the fetched default.
  Verify content or patch equivalence, including squash merges. A merged PR or
  clean status alone does not account for later commits, dirty changes,
  untracked files, or ignored data.
- **Remove — disposable:** inspected content proves the worktree is a completed
  temporary checkout, redundant copy, or superseded experiment with nothing
  worth retaining. State the evidence and account for any unpublished work.
- **Keep — active:** an open PR, distinct useful work, or ongoing task still
  needs the checkout. Say what it is for.
- **Keep — uncertain or blocked:** purpose, ownership, unpublished status,
  ignored data, or PR state remains unclear. Say what needs deciding.

Use judgment rather than asking the user to classify every worktree. Age,
branch names, being behind default, and an absence of recent activity are not
sufficient reasons to discard work. No age-based deletion in catch-up.

## 3. Remove and verify

Before removal, record path, branch, HEAD OID, dirty paths, unpublished work,
and the evidence for disposal. Immediately recheck HEAD, status, relevant
content (including untracked and ignored files), locks, and worktree mapping.
If anything changed, keep it and report the change instead of widening force.

Use `git worktree remove <path>` for a clean disposable linked worktree.
Use `git worktree remove --force <path>` only when all data it would erase has
been inspected and classified disposable. Never force a locked or protected
worktree. On failure, keep it and report the blocker.

Run `git worktree prune --dry-run -v`. Prune stale metadata only when every
entry it would remove is confirmed abandoned; preserve locked or temporarily
unavailable worktrees. Otherwise skip pruning and report the uncertain entries.

For empty-folder cleanup, use this repository's registered paths recorded before
remove/prune as ownership evidence, limited to worktrees confirmed abandoned.
Check `.claude/worktrees/` under the main checkout and legacy sibling locations
only for those exact paths. Skip missing roots; report permission, enumeration,
and removal errors rather than suppressing stderr. Compare literal absolute
paths, not `find -path` patterns containing checkout names.

Refresh `git worktree list --porcelain -z` before cleanup and compare each
candidate against every registered path, including locked entries. Only `rmdir`
a proven abandoned path when its registration is gone and it is an empty,
non-symlink directory; report failures and preserve it. Names (`<repo>-*`,
`wt-*`) and emptiness do not prove ownership. Report and preserve ambiguous
leftovers, including folders absent from the recorded inventory.

Re-read `git worktree list --porcelain` and the running checkout's status.
Carry removed and retained worktrees, reasons, and any failures into the
summary's **Reconciled** section. End at the summary; do not resume kept work.
