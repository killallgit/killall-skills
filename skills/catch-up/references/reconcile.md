# Reconcile

Account for every dangling change in the current checkout before the summary is
written, so the user resumes from a clean, true state. A **dangling** change is
anything not yet on the default branch or an open PR: staged, unstaged, and
untracked files (ignored files excluded), plus local commits the upstream lacks.

Reconciliation covers this checkout and its branch. Afterwards, follow
[worktrees.md](worktrees.md) for basic linked-worktree pruning. Age-based deletion
and repository-wide branch cleanup belong to `git-janitor`.

## 1. Fetch and resolve the default branch

`git fetch --prune`. Resolve the default branch from `origin/HEAD`, else from
the remote's forge: `gh repo view --json defaultBranchRef` on GitHub; on Forgejo
or Gitea, `default_branch` from `tea api --include --login <login> --repo
<owner>/<repo> '/repos/{owner}/{repo}'` (it exits 0 on errors, so require a 2xx
status line on stderr). Compare against `origin/<default>`, not the local copy,
which may be behind.

## 2. Classify each dangling change

Group changes by purpose, not by file: one fix spread across three files is one
group. For each group, record `HEAD`, separate staged (`git diff --cached`) and
unstaged (`git diff`) diffs, and a filesystem snapshot of its tracked and
untracked paths: presence, type, mode and raw bytes (or symlink target), without
following symlinks. For all classification, capture and comparison diff reads,
use `GIT_OPTIONAL_LOCKS=0`, `--no-textconv --no-ext-diff --binary` and exact
literal paths. Record assume-unchanged and skip-worktree flags (`git ls-files
-v`: lowercase and `S`/`s`, respectively) and effective filter and text
normalization settings (attributes and Git config). Retain flagged or converted
paths unless the raw snapshot proves the disposition covers all worktree
changes; diff equality alone is not proof. Classify from that snapshot; each
group lands in exactly one bucket, with the evidence noted:

- **Landed**: the result is already on `origin/<default>`. Evidence is content:
  the file matches `git show origin/<default>:<path>`, the hunk already appears
  there, or `git cherry` marks the commit as upstream. Work landed through a
  squash or a later rewrite counts as landed.
- **Scratch**: throwaway by nature: debug prints, temp and log files, stray
  build output, an editor's backup files.
- **PR work**: continues an open PR authored by the current `gh` user (Forgejo
  or Gitea: `login` from the same `tea api` call on `/user`). Evidence is
  overlap: the PR's diff touches the same files or the same feature, and the
  change reads as the next step of that PR's description.
- **Unclaimed**: everything else, including any group whose bucket rests on a
  guess. New work with no PR is unclaimed.

## 3. Act on each bucket

Act only on wholly owned paths: every staged and unstaged change on a path
must belong to the same action. Leave mixed or ambiguous paths untouched;
if separating them would leave a PR group incomplete, retain the whole group.

Immediately before any discard, check the whole group's exact target paths
against the current index and filesystem. Reject a directory at a file target
or a file or symlink blocking an ancestor; do not follow symlinks. Before
restore, list non-indexed paths from the checkout root with `git ls-files
--others -z` (no exclude rules, so ignored files are included). Compare these
entries only against tracked restore targets, protecting exact matches and
ancestor/descendant conflicts on path-component boundaries. A staged deletion
can leave an ignored replacement at the same path. Verify intended untracked
cleanup targets separately as below. On a conflict or uncertain check, retain
the group and report the blocker.

Immediately before each discard command, match current `HEAD`, both diffs,
index flags, conversion settings and the raw filesystem snapshot for the whole
group against the classification snapshot. On any mismatch or uncertainty,
retain the group and report why. If restore and clean are both needed, repeat
the whole-group check before the second command, allowing only the expected
effects of the first.

- **Landed** and **Scratch**: discard only with the content evidence from
  step 2, never a name or a timestamp alone. Use `git --literal-pathspecs
  restore --source=HEAD --staged --worktree -- <paths>` for tracked paths.
  For untracked cleanup, also verify each exact path is still a non-ignored
  untracked file or symlink. Only then use `git --literal-pathspecs clean -f --
  <paths>` on those files, never on directories or globs.
- **PR work** on the current branch: commit only the group's paths with a
  message describing the change; leave unrelated staged work staged.
- **PR work** for another PR:
  1. Capture only work that still matches the classification snapshot. Export
     the net tracked delta with `GIT_OPTIONAL_LOCKS=0 git --literal-pathspecs
     diff --no-textconv --no-ext-diff --binary HEAD -- <paths>`; copy untracked
     files separately. Never stage in the source, even with `git add -N`. Retain paths
     whose staged and unstaged work cancels out or cannot be represented
     unambiguously in the transfer.
  2. Apply in a clean worktree at the destination PR head. Compute the expected
     tree independently by applying the full capture to that parent in a
     temporary index, including the captured untracked files. Verify the
     destination commit has that parent and exactly that tree (including
     deletions, binary data and modes), then push. Read and fetch the published
     PR head; prove the verified commit is its ancestor (or equal) and its
     transferred paths still match there.
  3. Apply the whole-group discard checks above before discarding only the
     exact transferred paths. If any step fails or evidence is uncertain,
     preserve the source and report the blocker; retain any dirty destination
     worktree too.
- **Unclaimed**: leave in place, untouched.

## 4. Sync the branch

Skip sync if it would disturb retained paths, their staging, or protected
files. If a transfer failed or mixed ownership remains, leave the source
checkout as is and report it.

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
