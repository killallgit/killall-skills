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
| Find the branch's PR | `GET R/pulls?state=open`, match `head.ref`; merged or closed: `state=closed`, match `head.label` |
| Read a PR | `GET R/pulls/<n>`: `head.sha`, `head.ref`, `draft`, `merged`, `html_url`, `user.login` |
| Open a PR | `tea pulls create --base <default> --head <branch> --title <title> --description-file <file>` |
| Default branch | `GET R`: `default_branch` |
| Mark ready | `tea pulls edit <n> --ready` |
| Submitted reviews | `GET R/pulls/<n>/reviews` |
| Inline findings | `GET R/pulls/<n>/reviews/<id>/comments` |
| PR comments | `GET R/issues/<n>/comments` |
| Answer findings | `tea comment <n> "<body>"` |

## Reviews

A review has `state` (`APPROVED`, `REQUEST_CHANGES`, `COMMENT`, `PENDING`,
`REQUEST_REVIEW`), `commit_id`, `stale`, `dismissed` and `user.login`. A verdict
for the current head has `commit_id` equal to `head.sha`, is not `dismissed`,
and is not `PENDING` or `REQUEST_REVIEW`.

Threads cannot be replied to or resolved through the API. Answer all findings in
one `tea comment` that quotes each finding, and skip findings already answered
there.
