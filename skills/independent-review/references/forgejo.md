# Forgejo and Gitea

## Ground rules

- Written against tea 0.16.0; if a flag is missing, ask the user to upgrade
  `tea`.
- Fork PRs are not supported here. When the PR to work on has a null
  `head.repo`, or `head.repo.full_name` differs from `base.repo.full_name`,
  report review BLOCKED with `fork PRs on Forgejo are not supported` and stop
  before any checkout, push or comment; the user finishes it by hand.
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
| Find the branch's PR | `GET R/pulls?state=open`, match `head.ref`; merged or closed: `state=closed`, match `head.label` (**Branch lookups**) |
| Read a PR | `GET R/pulls/<n>`: `head.sha`, `head.ref`, `draft`, `merged`, `html_url`, `user.login` |
| Open a PR | `tea pulls create --base <default> --head <branch> --title <title> --description-file <file>` |
| Default branch | `GET R`: `default_branch` |
| Mark ready | `tea pulls edit --ready <n>` |
| Submitted reviews | `GET R/pulls/<n>/reviews` |
| Inline findings | `GET R/pulls/<n>/reviews/<id>/comments` |
| PR comments | `GET R/issues/<n>/comments` |
| Answer findings | `tea comment <n> "<body>"` |

## Branch lookups

A PR belongs to a branch only when the name matches and `head.repo.full_name` is
this repository. More than one open match stops before any write. When the
branch's own remote is another repository, its PR is a fork PR: stop as above
rather than opening a new one.

## Reviews

A review has `state` (`APPROVED`, `REQUEST_CHANGES`, `COMMENT`, `PENDING`,
`REQUEST_REVIEW`), `commit_id`, `stale`, `dismissed` and `user.login`. A verdict
for the current head has `commit_id` equal to `head.sha`, is not `dismissed`,
and is not `PENDING` or `REQUEST_REVIEW`.

Threads cannot be replied to or resolved through the API. Answer all findings in
one `tea comment` that quotes each finding, and skip findings already answered
there.
