# Reconcile

Account for every dangling change in the current checkout before the summary is
written, so the user resumes from a clean, true state. A **dangling** change is
anything not yet on the default branch or an open PR: staged, unstaged, and
untracked files (ignored files excluded), plus local commits the upstream lacks.

Reconciliation covers this checkout and its branch. Afterwards, follow
[worktrees.md](worktrees.md) for basic linked-worktree pruning. Age-based deletion
and repository-wide branch cleanup belong to `git-janitor`.

## 1. Fetch and resolve the default branch

`git fetch --prune`. Resolve the default branch from `origin/HEAD`, else
`gh repo view --json defaultBranchRef`. Compare against `origin/<default>`, not
the local copy, which may be behind.

## 2. Classify each dangling change

Group changes by purpose, not by file: one fix spread across three files is one
group. Read `git diff --cached` (staged) and `git diff` (unstaged) separately,
plus untracked file contents, before classifying. Each group lands in exactly
one bucket, with the evidence noted:

- **Landed**: the result is already on `origin/<default>`. Evidence is content:
  the file matches `git show origin/<default>:<path>`, the hunk already appears
  there, or `git cherry` marks the commit as upstream. Work landed through a
  squash or a later rewrite counts as landed.
- **Scratch**: throwaway by nature: debug prints, temp and log files, stray
  build output, an editor's backup files.
- **PR work**: continues an open PR authored by the current `gh` user. Evidence
  is overlap: the PR's diff touches the same files or the same feature, and the
  change reads as the next step of that PR's description.
- **Unclaimed**: everything else, including any group whose bucket rests on a
  guess. New work with no PR is unclaimed.

## 3. Act on each bucket

Act only on wholly owned paths: every staged and unstaged change on a path
must belong to the same action. Leave mixed or ambiguous paths untouched;
if separating them would leave a PR group incomplete, retain the whole group.

- **Landed** and **Scratch**: discard only with the content evidence from
  step 2, never a name or a timestamp alone. Use `git restore --source=HEAD
  --staged --worktree` for tracked paths and `git clean -f` for untracked files,
  using `git --literal-pathspecs` with exact file paths after `--`, never
  directories or globs.
- **PR work** on the current branch: commit only the group's paths with a
  message describing the change; leave unrelated staged work staged.
- **PR work** for another PR:
  1. Record source `HEAD`, both source diffs (`--binary`), and the group's
     untracked path list, contents and modes. With `GIT_OPTIONAL_LOCKS=0`,
     export the net tracked delta with `git diff HEAD --binary -- <paths>`
     using exact literal paths; copy untracked files separately. Use the same
     setting for source diff reads. Never stage in the source, even with
     `git add -N`. Retain paths whose staged and unstaged work cancels out or
     cannot be represented unambiguously in the transfer.
  2. Apply in a clean worktree at the destination PR head. Compute the expected
     tree independently by applying the full capture to that parent in a
     temporary index, including the captured untracked files. Verify the
     destination commit has that parent and exactly that tree (including
     deletions, binary data and modes), then push. Read and fetch the published
     PR head; prove the verified commit is its ancestor (or equal) and its
     transferred paths still match there.
  3. Immediately before discarding, match source `HEAD`, both diffs, and the
     untracked path list, contents and modes to the snapshot. Only then discard
     the exact transferred paths as above. If any step fails or evidence is
     uncertain, preserve the source and report the blocker; retain any dirty
     destination worktree too.
- **Unclaimed**: leave in place, untouched.

## 4. Sync the branch

Skip sync if it would disturb retained paths or their staging. If a transfer
failed or mixed ownership remains, leave the source checkout as is and report it.

- **On the default branch**: `git merge --ff-only origin/<default>`.
- **On a branch whose PR merged**: leave it; report that it landed.
- **On any other branch**: rebase onto `origin/<default>` with `--autostash` so
  unclaimed changes ride along. Resolve mechanical conflicts. For a conflict
  that needs judgement, run `git rebase --abort`, report the conflict, and skip
  the push.

Push the branch with `--force-with-lease` when it has an open PR and gained a
commit or a rebase.

Reconcile is done when every dangling change has a recorded disposition and
`git status` shows only changes deliberately retained.

## 5. Record

Carry into the summary's **Reconciled** section one line per group: the paths,
the bucket, the action, and the evidence. Discarded work leaves no other trace,
so this record is the only way the user can see what went and why.
