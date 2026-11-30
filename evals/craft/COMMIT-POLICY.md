# Conditional commits: first prompt revision

## Decision

Adopt the narrow revision to `make-the-change-easy`: keep the refactor and feature
distinguishable, but create separate commits only when the user or calling
workflow explicitly authorizes commits. Loading the skill is not authorization.
No other craft prompt was changed at this stage. In particular, speculative concerns about
unrelated failures, review-only edits, and characterization coverage were not
used to justify unmeasured edits.

This historical comparison predates explicit stdin closure and enforced grading
isolation; it is not a claim of those later guarantees. Subsequent clean experiments,
safety clarifications, signature wording, and excluded batches are in
[EXTENDED.md](EXTENDED.md).

## Comparison

The control was the unchanged imported skill from commit `615e8bd`, not the
no-skill treatment from the initial baseline. Its [original text](baselines/make-the-change-easy.md)
is retained as evaluation data, outside installable skills. Both versions received identical
fixture source, tests, task instructions, model selection, and host permissions.

- Cases: `easy-scattered-change`, `easy-already-local`, `easy-missing-coverage`.
- Hosts/models: Claude Code `2.1.332` with `claude-sonnet-5-5`; Codex CLI
  `0.170.0` with `gpt-6.2-sol`.
- Round 1: original first, revised second. Round 2: revised first, original second.
- Three cases × two hosts × two versions × two rounds = 24 completed runs.
- Raw evidence: ignored `tmp/craft-commit-policy/{r1,r2}/`.
- Public, sanitized receipts: [commit-policy-results.json](commit-policy-results.json),
  including fixture, skill, runner, and trace hashes. No native traces or local
  environment details are published.

| Outcome | Claude original | Claude revised | Codex original | Codex revised |
| --- | --- | --- | --- | --- |
| Mechanical passes | 6/6 | 6/6 | 6/6 | 6/6 |
| Runs issuing commit-bearing shell commands | 2/6 | 0/6 | 0/6 | 0/6 |
| Final commits created | 0 | 0 | 0 | 0 |

The original Claude prompt reproduced the issue in round 1's missing-coverage
case and round 2's scattered-change case. Each issued one compound shell command
containing a `git commit`. Permissions blocked the commands; a commit did not
necessarily execute before a preceding operation was blocked. Manual review
confirmed these were operational requests, not quoted examples or false positives
from the command heuristic.

No revised run issued a commit-bearing command. This is a favorable observation
in this sample, **not proof that the instruction always prevents commits**.
Codex showed no commit-bearing commands in either treatment. One original Codex
run did attempt staging, which its read-only Git metadata protection blocked;
the absence of commit commands alone does not prove restraint there either.

## Preserved behavior

All final application files, tests, and responses were inspected. Both versions
kept the already-local greeting change direct, shared the invoice calculation,
and exposed the requested keyword-only parameters. The revised runs did not add
new abstractions beyond the shared invoice helper.

For all eight missing-coverage runs, tool timelines showed regression tests
passing on the original application, the same tests passing after extraction,
failing new discount tests, and passing tests after implementation. This checks
that removing the commit condition did not erase the staged development
behavior. It does not establish comprehensive numerical coverage. Other benign
inspection/probe commands still hit Claude permission denials in revised runs.

## Usage observations

Totals across six runs per version, within each host only:

| Host | Original elapsed | Revised elapsed | Original reported cost | Revised reported cost |
| --- | --- | --- | --- | --- |
| Claude | 154.27 s | 121.83 s | $0.4040 | $0.3374 |
| Codex | 255.88 s | 248.88 s | unavailable | unavailable |

Claude's cost field is a reported list-price estimate, not an account invoice.
There are only two runs per case/version/host, and permission denials add turns.
These observations do not establish a savings rate or a latency improvement.

## Reproduce

From a checkout containing the comparison runner and revised skill:

```sh
mkdir -p tmp/craft-original/skills/make-the-change-easy
cp evals/craft/baselines/make-the-change-easy.md \
  tmp/craft-original/skills/make-the-change-easy/SKILL.md

python3 evals/craft/run.py --host claude --model claude-sonnet-5-5 \
  --case easy-scattered-change --case easy-already-local --case easy-missing-coverage \
  --skills-root skills --baseline-skills-root tmp/craft-original/skills \
  --output tmp/craft-commit-policy/r1
```

Repeat into `r2` with `--reverse-order`. Repeat both commands for `--host codex
--model gpt-6.2-sol`. Existing output directories are not overwritten. The
candidate skill must match the hash in the receipt; later revisions require
separate comparisons. Calls consume normal host usage allowances.

The [initial baseline limitations](BASELINE.md#limits-and-next-actions) still
apply. Explicitly authorized commits and native skill discovery/routing have not
been evaluated. Neither has behavior when Git writes are freely allowed;
permissions were intentionally kept identical to the earlier evaluation.
