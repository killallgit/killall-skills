# Forgejo and Gitea

## Ground rules

- Written against tea 0.16.0; if a flag is missing, ask the user to upgrade
  `tea`.
- Pick the login from `tea logins ls` whose URL or SSH host matches the remote.
- Pass `--login <login> --repo <owner>/<repo>` on every command, in long form.
  Put all flags before the endpoint or number.
- `GET <path>` below means:
  `tea api --include --login <login> --repo <owner>/<repo> '<path>'`
  `tea` fills `{owner}` and `{repo}` from `--repo`.
- `tea api` exits 0 on HTTP errors. Read the status line that `--include` writes
  to stderr (`HTTP/2.0 404 Not Found`) and require 2xx. An error body is a
  failed read, not an empty result.
- Read lists with `?limit=50&page=N` (`&` after another query) until a page is
  empty or adds no new `id`. Some endpoints ignore `page` and return everything.

`R` below is `/repos/{owner}/{repo}`, so write it out in the command.

## Equivalents

| Need | Use |
| --- | --- |
| Default branch | `GET R`: `default_branch` |
| Read a PR | `GET R/pulls/<n>`: fields below |
| Open PR for a branch | `GET R/pulls?state=open`, match `head.ref` (**Branch lookups**) |
| My open PRs | the same list, `user.login` equal to `login` from `GET /user` |
| Merged heads of a branch | `GET R/pulls?state=closed`, keep `merged` with that branch as `head.label` (**Branch lookups**), then `git ls-remote <remote> 'refs/pull/<n>/head'` |
| Check out a PR | see **Checking out a PR** |
| Open a PR | `tea pulls create --base <default> --head <branch> --title <title> --description-file <file>` |
| Edit title or body | `tea pulls edit --title <title> --description-file <file> <n>` |
| Ready or draft | `tea pulls edit --ready <n>` or `tea pulls edit --draft <n>` |
| Update someone else's branch | `tea api --include --login <login> --repo <owner>/<repo> -X POST 'R/pulls/<n>/update?style=merge'` |
| Commit statuses | `GET R/commits/<sha>/statuses` |
| Workflow runs | `tea actions runs ls` |
| Required checks and reviews | `GET R/branches/<base>` |
| Submitted reviews | `GET R/pulls/<n>/reviews` |
| Inline findings | `GET R/pulls/<n>/reviews/<id>/comments` |
| Comment on a PR or issue | `tea comment <n> "<body>"` |
| Open issues | `tea issues ls` |
| Issues a PR closes | closing keywords in the PR body and commit messages |

## Branch lookups

Forks can share a branch name. A PR belongs to a branch only when the name
matches and `head.repo.full_name` is the repository of the branch's own remote.
More than one match, or a null `head.repo` (deleted fork), is ambiguous: stop before
any write. In the merged-heads survey, report the branch as unfinished.

## Checking out a PR

- Same repository: `git fetch <remote> <head.ref>`, then
  `git switch <head.ref>`.
- Fork: `git fetch <head.repo.clone_url> <head.ref>:pr-<n>`, then
  `git switch pr-<n>`. Update it there with
  `git pull --ff-only <head.repo.clone_url> <head.ref>`. Push only with an
  explicit destination, keeping any lease:
  `git push <head.repo.clone_url> pr-<n>:<head.ref>`.

## Fields

| `gh` | Forgejo |
| --- | --- |
| `headRefOid` | `head.sha` for an open PR. Merged: `git ls-remote <remote> 'refs/pull/<n>/head'` (`head.sha` follows the live branch) |
| `headRefName` | `head.ref`; `head.label` once the branch is deleted (`head.ref` is then `refs/pull/<n>/head`) |
| `baseRefName` | `base.ref` |
| `isDraft` | `draft` |
| `isCrossRepository` | `head.repo.full_name` differs from `base.repo.full_name` |
| `url`, `author` | `html_url`, `user.login` |
| merge commit | `merge_commit_sha` |

## Updating someone else's branch

The update endpoint has no head guard, so the PR re-read just before it is the
only protection.

## Checks

There are no check runs; Actions report as commit statuses. Read the value from
`status` (`state` is null). Each `context` has many rows in no set order: the
highest `id` wins. `success` and `skipped` pass, `pending` waits, `failure`,
`error` and `warning` fail.

The base branch read (`GET R/branches/<base>`) gives `protected`,
`enable_status_check`, `status_check_contexts` (may be glob patterns) and
`required_approvals`.

## Reviews

There is no `reviewDecision`. Each review has `state` (`APPROVED`,
`REQUEST_CHANGES`, `COMMENT`, `PENDING`, `REQUEST_REVIEW`), `commit_id`,
`stale`, `dismissed`, `official` and `user.login`.

- Approval: enough `official`, undismissed `APPROVED` reviews for
  `required_approvals`, with `commit_id` equal to the pinned SHA.
- Changes requested: an undismissed `REQUEST_CHANGES` that the same reviewer has
  not replaced with a later approval.

Threads cannot be replied to or resolved through the API. Answer findings in one
`tea comment` that quotes each finding.

## Merge

`tea pulls merge` cannot pin the head, so merge through the API:

```bash
tea api --include --login <login> --repo <owner>/<repo> -X POST \
  -f Do=squash -f head_commit_id=<pinned-sha> \
  '/repos/{owner}/{repo}/pulls/<n>/merge'
```

Add `-f MergeTitleField='<title>'`, also before the endpoint, when the
repository needs a set title. Leave `force_merge` unset. A status outside 2xx
means not merged; read the message. Confirm with a fresh PR read: `merged` and
`merge_commit_sha`. A 2xx with `merged` still false is not merged yet (it may be
queued): report that, and do not send the merge again.
