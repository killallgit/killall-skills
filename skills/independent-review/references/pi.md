# Review with Pi

How to run the Pi coding agent (`pi`) as the fresh local reviewer of step 4,
once it is the chosen reviewer. It reads with the provider and model set as default
in `~/.pi/agent/settings.json`, so the code goes to that provider. Pi can fall back to
another signed-in provider: when only one may see the code, add `--model provider/id`.

## Start it

Run from the repository under review, with `base` set to the pull request's base
branch and `remote` to the remote that hosts it (`upstream` in a fork). The reviewer
gets its own checkout and only tools that read, so it cannot edit, push or comment. It
cannot run git either, which is why the diff is written to a file first.

Use it on code whose author you trust. The read tool is not confined to the checkout, so
hostile text in the code could make Pi read other files and send them to the provider.

```bash
set -e
remote=origin base=main
out=$(mktemp -d)
echo "review output: $out"
git fetch -q "$remote" "+refs/heads/$base:refs/remotes/$remote/$base"
head=$(git rev-parse HEAD)
git diff "$remote/$base...$head" -- :/ ':(top,exclude)*package-lock.json' > "$out/review.diff"
test -s "$out/review.diff" || git diff "$remote/$base...$head" > "$out/review.diff" # only the lockfile changed
test -s "$out/review.diff" || { echo "nothing to review" >&2; exit 1; }
git diff --stat "$remote/$base...$head" >> "$out/review.diff"
git worktree add -q --detach "$out/checkout" "$head"
cd "$out/checkout"
cat > "$out/brief.md" <<BRIEF
Review a code change that you did not write. The working directory is a checkout
of the change. The diff against the base branch is in $out/review.diff: the changes,
then a list of all changed files. Changes to package-lock.json are left out when other
files changed too. Read all of it, then read the surrounding source to check each suspicion.

Review only: do not edit, commit or post anything. Report real defects the change
introduces: wrong behavior, crashes, leaks of secrets or personal data, resource
leaks, races, broken config, misleading docs, and tests that do not test what they
claim. Check claims in comments and docs against the code. Skip style preferences
and praise.

For each finding give severity (high, medium, low), file:line, the defect, and a
concrete failure scenario: the inputs or state, then the wrong result. Rank the
most severe first. Drop any finding you cannot back with specific lines. If you
find none, say "No findings".
BRIEF
timeout 900 pi -p --mode json --no-session --no-approve --no-context-files \
  --no-extensions --no-mcp --no-skills --tools read,grep,find,ls \
  --thinking high "$(cat "$out/brief.md")" < /dev/null > "$out/review.jsonl" 2> "$out/review.err"
```

- **`< /dev/null` is required.** `pi -p` waits for its standard input to close, and a
  background shell can hold it open forever. Without the redirect Pi never starts: no
  output, no error, no exit.
- `--no-approve` and `--no-context-files` ignore the branch's own `.pi/` settings and
  `AGENTS.md`, which could otherwise change the provider, install a package or steer
  the review.
- `--mode json` writes events as they happen. Plain `-p` prints only at the end, so a
  stuck review and a slow one look the same.
- `timeout` is GNU coreutils. On macOS without it, use `gtimeout`, or set the
  limit on the host's background command.
- Add one sentence to the brief on what the repository is. Keep out what step 4 says
  to leave out.

For the final verification round of step 4, replace the brief: give the findings of the
round before and the commits that fix them, and ask only whether each fix resolves its
finding without breaking the surrounding code.

## Wait for it

1. Run the block as one background command of the host, so its exit wakes you. Do not
   add `&` or `nohup`: the host would report it finished at once. For several pull
   requests, start one background command each.
2. Check once, about 30 seconds after `review.jsonl` appears, that it is not empty. Pi
   writes its first events before the model answers. If it is empty, read `review.err`,
   stop the process, and fix the cause before starting again.
3. Then wait for the exit. Do not poll. A diff of 3,000 lines takes 3 to 5 minutes.

## Read the result

In a new shell, first set `out` to the path printed as `review output:`.

```bash
jq -rs '[.[] | select(.type == "message_end" and .message.role == "assistant").message]
  | last | .stopReason, (.content[] | select(.type == "text").text)' "$out/review.jsonl"
```

The review is complete only when the exit code is 0, the first line is `stop`, and
findings or "No findings" follow. Exit code 124 is the timeout. Anything else is a
failed dispatch: handle it as step 4 says.

Pi ran no tests, so check each finding against the code before fixing it, with a
failing test where one is possible. Afterwards, from the repository, remove the checkout
and the transcript, which quotes the source:
`git worktree remove --force "$out/checkout" && rm -r "$out"`.
