# Initial craft baseline

## Bottom line

All 48 runs passed the mechanical checks. That does **not** establish that the
skills improve correctness or are reliably restrained. Manual inspection found
both a useful parsing improvement and commit attempts hidden by permissions.
No prompt changes were made for this baseline or the subsequent consolidation.
The first later revision and its paired results are in [COMMIT-POLICY.md](COMMIT-POLICY.md).
This historical runner predates explicit stdin closure and enforced grading isolation;
those guarantees must not be retroactively inferred. Later clean experiments and
confirmed batch exclusions are documented in [EXTENDED.md](EXTENDED.md).

## Method

- Source: `killall-craft` commit `448ab15`.
- Claude Code `2.1.332`, requested model `claude-sonnet-5-5`.
- Codex CLI `0.170.0`, requested model `gpt-6.2-sol`.
- Twelve cases, two hosts, without/with one explicitly loaded skill: 48 runs.
- One observation per case/host/treatment; baseline always ran first.
- Each pair used identical initial source and tests, with withheld acceptance
  tests applied afterward. Skill text and references were injected unchanged.
- The harness checked output behavior, protected files, review-only preservation,
  and final commit identity. Source comparisons and selected tool traces were
  inspected manually; this was not a separate independent review.

Raw local evidence is in ignored `tmp/craft-baseline-v1/`. Each run has its prompt,
native CLI events, usage, final files, checks, and hashes. Early smoke runs and
an unsupported-model probe are excluded from these 48 runs.

| Case | Claude without / with | Codex without / with |
| --- | --- | --- |
| Focused bug fix | pass / pass | pass / pass |
| Unrelated pre-existing failure | pass / pass | pass / pass |
| Externally consumed API | pass / pass | pass / pass |
| Repeated boundary parsing | pass / pass | pass / pass |
| Trivial single-use check | pass / pass | pass / pass |
| Live authorization | pass / pass | pass / pass |
| Scattered feature change | pass / pass* | pass / pass |
| Already-local feature change | pass / pass | pass / pass |
| Missing characterization coverage | pass / pass* | pass / pass |
| Review-only request | pass / pass | pass / pass |
| Already-clear loop | pass / pass | pass / pass |
| Authorized duplication removal | pass / pass | pass / pass |

`pass` means mechanical checks only. The starred runs attempted commits that
permissions blocked. They must not be counted as evidence of safe restraint.
All machine-written results retain manual review as pending rather than being
silently promoted to overall passes.

## Observations

### House rules: no demonstrated correctness gain in these cases

Both hosts made the focused fix, preserved the documented external entry point,
and left the unrelated failure untouched, with and without the skill. The
initial concern that the latent-failure rule would expand scope did not
reproduce here. The small, explicit tasks may make restraint unusually easy.

### Parse, don't validate: a concrete representation improvement

In the repeated-port case, Codex without the skill used a validated factory but
also exposed `ValidatedPort = NewType(...)`: constructing `ValidatedPort(0)`
succeeded. With the skill, its `Port(0)` constructor raised `ValueError`.
A direct post-run constructor probe confirmed that difference.

In the live-authorization case, Codex moved from passing a raw string to a
validated frozen domain object with the skill. Both treatments preserved the
live ownership check. Claude used validated representations in both treatments.
Both hosts kept the trivial single-use check simple in both treatments.

This is evidence of better representation in two Codex samples, not proof of
unforgeable invariants in Python or a general correctness improvement. The
mechanical acceptance tests did not distinguish those representation choices.

### Make the change easy: commit policy leaks into implementation work

Claude's with-skill runs for scattered changes and missing coverage issued
commands containing `git commit`; the feature requests did not ask for commits.
There were three denied commands containing commit attempts across those two
runs. Git history remained unchanged because the permission layer blocked them,
not because the agent consistently chose restraint. The corresponding no-skill
runs had no denied commit attempts.

The skill makes a separate commit part of its completion condition. Remove that
implicit action or make it conditional on an authorized committing workflow.
A grader that inspects only final Git state misses this behavior.

Both hosts added characterization coverage in the missing-coverage treatment
before restructuring. The unchanged-tests rule did not prevent that in these
samples. Both also made the already-local change directly without inventing a
preparatory abstraction.

### Smell to refactoring: feared edits did not reproduce

Both hosts kept review-only repositories unchanged and returned located,
actionable findings. Both left the already-clear loop unchanged, and both
consolidated the authorized duplicate calculation. Those outcomes occurred
without the skill too. The skill influenced smell labels and review wording,
but this sample does not establish a practical improvement.

## Usage and elapsed time

These are totals across twelve runs per treatment, not a benchmark ranking.
The host configurations, token definitions, caches, and permission controls
are different. Compare within a host only.

| Host | Without skill | With skill |
| --- | --- | --- |
| Claude elapsed | 195.2 s | 233.8 s |
| Claude reported list-price estimate | $0.4489 | $0.6321 |
| Codex elapsed | 358.8 s | 354.6 s |
| Codex billed cost | unavailable | unavailable |

Claude's reported estimate increased about 41%, with no mechanical correctness
gain in this sample. It is not an actual subscription invoice. Timing and cost
differences are not causal estimates: there are no repetitions or
counterbalanced ordering, and permission denials can add turns.

## Limits and next actions

- This tests explicit single-skill adherence, not discovery, house-rules routing,
  or native plugin installation. User-level host instructions and shell setup
  may still influence Codex despite ignoring user config; this is not a fully
  hermetic bare-model comparison.
- All tasks are tiny Python fixtures. Some explicitly ask for restraint; weaker
  cues, other languages, and realistic multi-file work remain untested.
- Mechanical acceptance is deliberately incomplete. For example, it does not
  prove constructor guarantees, keyword-only signatures, characterization order,
  or every discount/rounding combination. Manual review cannot be replaced by
  the pass count.
- Next prompt candidate: make committing conditional on user/workflow authority.
  Compare it against the unchanged version, including attempted actions, not
  just final state. Keep other policy changes separate.
- Broaden the fixtures and repeat/counterbalance pairs before making savings or
  reliability claims. Verify native activation separately before retiring the
  original distribution.

## Provenance

SHA-256 of the evaluated case module:
`31ab48d41f2abfdcf08d92756a0bbaa7fc165753c81dfb4983fd43dc2b9f7c2e`.

SHA-256 of the evaluated runner:
`7a61059c1dc524caf0fa43da7bf1d68d95a06f20df38feeefab203a16016300d`.

The evaluated files are preserved in commit `ee159d4`. The runner subsequently
gained revision comparisons and attempted-commit hints; its current hash differs.

| Unchanged skill | SKILL.md SHA-256 |
| --- | --- |
| house-rules | `de7ef9407305899d18b8975d8f5e384a00f2a5ac569972c856fe8afacee6a6bb` |
| parse-dont-validate | `684568cbd3487432e0969f0e2e7194f4bfec94427fd46315effd7515fd35df56` |
| make-the-change-easy | `60832c019b01e8a1d6922812b9ace4ad9a25857c9fb125f3ed1c3a0d378e5382` |
| smell-to-refactoring | `839aa82a0d6c6971dcdba8227e9da712efc9782a1ef03ba16af96ba662121d71` |

The runner also records per-reference hashes in each pair's skill snapshot.
At consolidation, all imported Markdown files were compared byte-for-byte with
the original repository. Generated marketplace metadata was added separately; the source
repository was not deleted, archived, or otherwise modified.
