# Forgejo and Gitea

## Ground rules

- Pick the login from `tea logins ls` whose URL or SSH host matches the remote.
- Pass `--login <login> --repo <owner>/<repo>` on every command, in long form.
- `GET <path>` below means:
  `tea api --include --login <login> --repo <owner>/<repo> '<path>'`
  `tea` fills `{owner}` and `{repo}` from `--repo`.
- `tea api` exits 0 on HTTP errors. Read the status line that `--include` writes
  to stderr (`HTTP/2.0 404 Not Found`) and require 2xx. An error body is a
  failed read, not an empty result.
- Read lists with `?limit=50&page=N` (`&` after another query) until a page is
  empty. Issue comments arrive all at once; read them once.

`R` below is `/repos/{owner}/{repo}`, so write it out in the command.

## Equivalents

| Need | Use |
| --- | --- |
| Default branch | `GET R`: `default_branch` |
| Read a PR | `GET R/pulls/<n>`: fields below |
| Open PR for a branch | `GET R/pulls?state=open`, match `head.ref` |
| My open PRs | the same list, `user.login` equal to `login` from `GET /user` |
| Merged heads of a branch | `GET R/pulls?state=closed`, keep `merged` with that branch as `head.label`, read `head.sha` |
| Check out a PR | `git fetch <remote> <head.ref>` (fork: `git fetch <head.repo.clone_url> <head.ref>:<head.ref>`), then `git switch <head.ref>` |
| Open a PR | `tea pulls create --base <default> --head <branch> --title <title> --description-file <file>` |
| Edit title or body | `tea pulls edit <n> --title <title> --description-file <file>` |
| Ready or draft | `tea pulls edit <n> --ready` or `--draft` |
| Update someone else's branch | `tea api --include --login <login> --repo <owner>/<repo> -X POST 'R/pulls/<n>/update?style=merge'` |
| Commit statuses | `GET R/commits/<sha>/statuses` |
| Workflow runs | `tea actions runs ls` |
| Required checks and reviews | `GET R/branch_protections`, rule for the base branch |
| Submitted reviews | `GET R/pulls/<n>/reviews` |
| Inline findings | `GET R/pulls/<n>/reviews/<id>/comments` |
| Comment on a PR or issue | `tea comment <n> "<body>"` |
| Open issues | `tea issues ls` |
| Issues a PR closes | closing keywords in the PR body and commit messages |

## Fields

| `gh` | Forgejo |
| --- | --- |
| `headRefOid` | `head.sha` |
| `headRefName` | `head.ref`; `head.label` once the branch is deleted (`head.ref` is then `refs/pull/<n>/head`) |
| `baseRefName` | `base.ref` |
| `isDraft` | `draft` |
| `isCrossRepository` | `head.repo.full_name` differs from `base.repo.full_name` |
| `url`, `author` | `html_url`, `user.login` |
| merge commit | `merge_commit_sha` |

## Checks

There are no check runs; Actions report as commit statuses. Read the value from
`status` (`state` is null). Each `context` has many rows in no set order: the
highest `id` wins. `success` and `skipped` pass, `pending` waits, `failure`,
`error` and `warning` fail.

The protection rule gives `enable_status_check`, `status_check_contexts` (may be
glob patterns), `required_approvals` and `block_on_outdated_branch`.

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
  '/repos/{owner}/{repo}/pulls/<n>/merge' \
  -f Do=squash -f head_commit_id=<pinned-sha>
```

Add `-f MergeTitleField='<title>'` when the repository needs a set title. Leave
`force_merge` unset. A status outside 2xx means not merged; read the message.
Confirm with a fresh PR read: `merged` and `merge_commit_sha`.
