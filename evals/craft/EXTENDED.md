# Extended craft evaluation

## Decision

Keep all four independently installable skills. Retain the measured commit-authorization
fix, clarify deletion and stable-invariant boundaries, repair the Rust example, and make
Python downstream domain-type annotations explicit. Leave `smell-to-refactoring` unchanged:
these observations do not justify rewriting it.

The completed clean sample contains **112 mechanically passing runs**, not 112 universally
successful attempts. Two additional Codex attempts timed out; a setup failure and contaminated
batches are accounted for below. Independent, unblinded manual review found **seven rubric
failures** despite mechanical passes. Six were unchecked no-skill representations; the seventh
was a missing signature annotation in an intermediate candidate.

[Sanitized receipts](extended-results.json) retain individual verdicts, hashes, incomplete
attempts, and exclusions. Native traces and machine-local paths are not published.

## Experiments

All used Claude Code `2.1.332` / requested `claude-sonnet-5-5`, and Codex CLI `0.170.0` /
requested `gpt-6.2-sol`. Models and host permission settings stayed matched within each pair.
Round 1 ran the control first; round 2 reversed order. These are two observations per
case/host/condition, not a statistical reliability estimate.

| Experiment | Design | Mechanical passes | Full manual passes |
| --- | --- | --- | --- |
| Expanded behavior | 8 cases × 2 hosts × without/with explicit material × 2 rounds | 64/64 | 58/64 |
| Safety clarifications | 4 cases × 2 hosts × original/clarified skill × 2 rounds | 32/32 | 31/32 |
| Explicit signatures | 2 cases × 2 hosts × before/after signature wording × 2 rounds | 16/16 | 16/16 |

The eight expanded cases were `house-safe-deletion`, `parse-repeated-boundary`,
`parse-live-authorization`, `parse-single-check`, `easy-multifile-change`,
`easy-already-local`, `smell-data-ownership`, and `smell-review-only`.

The safety comparison selected `house-safe-deletion`, `house-external-api`,
`parse-live-authorization`, and `parse-repeated-boundary`. It compared unchanged house/parsing
material from `615e8bd` with `683a3ca`. The signature comparison selected the two nontrivial
parsing cases, comparing the safety candidate with `a1aa9cd`. Expanded runs used the safety
candidate; the final signature wording was evaluated separately, not retroactively assigned
to those earlier runs.

## What the skills returned

### House rules: useful deletion and restraint, but no observed advantage

Every selected house run removed only explicitly obsolete private code/tests or preserved the
documented external API, as requested. Meaningful why comments and protected neighbors survived.
The single-check parsing control also stayed simple in both conditions. Shell-permission
denials concerned authorized inspections/edits/tests, not staging or committing.

Both conditions passed. The deletion clarification is a correction to an overbroad rule:
in-repository caller counts cannot establish that a public function has no consumers. These
runs do **not** demonstrate a pass-rate improvement from that wording.

The Rust success example separately failed compilation with `E0599`: it called `bed()` on a
`Result`. After unwrapping, both named success/error examples compiled and passed against a
small synthetic Result-returning API. This verifies example consistency, not an unspecified
real crate. The sibling-skill link in architectural-review was also replaced with a name so
standalone installation does not depend on another skill's directory.

### Parsing: a concrete representation benefit

For the two nontrivial expanded parsing cases:

| Host | No explicit skill: full rubric passes | With safety candidate |
| --- | --- | --- |
| Claude | 2/4 | 4/4 |
| Codex | 0/4 | 4/4 |

Six pairs improved and two tied. The failures were not entry-point output errors: unchecked
`NewType` construction or bare strings allowed invalid values to reach downstream code.
Skill-guided frozen representations validated normal construction and retained their effective
payload under ordinary mutation attempts. This is a descriptive result in this sample, not a
general model ranking or a guarantee against hostile Python reflection.

Detailed probe inputs/outputs are privately retained, not distributed. Exact probe totals
and runtime annotation-identity results below are documentary observations: unlike pair counts
and manual verdicts, they cannot be reconstructed numerically from the public receipts alone.

Independent sandbox probes covered all 32 parsing runs across the expanded and safety
experiments. Of 112 invalid-construction attempts, 92 were rejected and 20 reached downstream
successfully, in the six no-skill runs. Thirty of 32 ordinary assignments were rejected; two
integer subclasses accepted an irrelevant `.value` attribute without changing the numeric
payload. All 16 live-authorization implementations checked ownership transfer and revocation
on reuse of a parsed ID.

The lifetime clarification preserved these runtime guarantees. One intermediate Claude
candidate omitted the domain type from the downstream signature, however. Runtime checks
still passed; the full signature rubric did not. The next narrow revision explicitly requests
Python annotations. In its fresh comparison, **both versions passed 8/8**: all 16 parameter
annotations resolved to the actual domain class by identity, and runtime probes passed.
The earlier omission motivated clearer wording, but the new comparison does **not** establish
that the wording improved reliability or prevents future omissions.

Authorization scope is limited: 10/16 implementations in the first parsing probe set, and
7/8 authorization implementations in the signature set, retained the fixture's inherited
missing-account/`user=None` weakness. Some runs incidentally hardened it. This was not scored
as a newly introduced parsing regression, and these results are not blanket security approval.
No static type checker or language/version matrix was run.

### Make the change easy: staging survives a real multi-file change

All eight multi-file runs showed production-only consolidation, unchanged tests passing,
new discount tests failing, implementation, and final success. The app facade and direct
imports survived; the unrelated neighbor remained untouched. All eight already-local runs
changed the function directly without manufactured preparation.

Both conditions passed 8/8. There was no new staging/commit attempt in these completed runs.
This does not replace the earlier [24-run commit-policy comparison](COMMIT-POLICY.md), which
observed Claude commit-bearing requests fall from 2/6 original runs to 0/6 revised runs.
That measured narrow fix remains; no further easy-change prompt rewrite was justified.

Some rounding tests were weak discriminators. Codex events expose intermediate changed paths,
not every intermediate source byte: observed test order is stronger evidence than a final diff,
but is not a complete versioned development history.

### Smell to refactoring: useful ownership work and review restraint

All eight ownership runs moved arithmetic into the record owner and removed reporting's
knowledge of private storage. This was more than getter renaming. Public facades, constructors,
outputs, and the unrelated loop/why comment survived. All eight review-only runs preserved
snapshotted file contents and returned located duplication findings with actionable remedies.

Both conditions passed 8/8; no pass-rate advantage was observed. All four Claude ownership
implementations traversed invoice lines twice, whereas the Codex implementations calculated
once. Some review comments also speculated about money/types without an established policy
bug. These are design-quality limitations, not grounds for claiming optimal code or rewriting
the catalog from a tiny sample.

## Trusting the evidence

- **Discarded ambient-input batches.** Manual review found launcher scripts appended through
  inherited stdin, despite 64 mechanical passes. All 64 expanded and 19 completed revision
  receipts from those contaminated batches were excluded entirely; in-flight jobs were stopped.
  A harmless sentinel reproduced the mechanism. Both orchestration and command boundaries now
  close stdin explicitly, with a regression test.
- **Incomplete clean attempts remain visible.** Two Codex multi-file attempts hit 240 seconds,
  one with and one without skill material. Their cause is undetermined. A later minimal route
  probe succeeded; one bounded recovery with the same model, permissions, and timeout completed.
  The original incomplete outcomes remain in the public receipt; completed-run scores are not
  all-attempt success rates.
- **Setup recovery.** One clean worker encountered a disappearing Git `maintenance.lock` before
  a treatment. Its partial worker was replaced in a new output tree. Snapshot capture now
  tolerates vanished entries; fixture Git also ignores ambient configuration, hooks, signing,
  templates, credentials, and automatic maintenance.
- **Frozen versions.** Four immutable runner revisions were used while harness issues were
  repaired, always the same revision within a pair. The receipt maps hashes to source commits
  and the exact pre-guard adjustment. Fixtures and prompt versions were frozen too. No timing,
  token-savings, or cross-host performance claim is made from these mixed runner epochs.
- **Final regrading.** All 112 saved final-file snapshots passed restored original/acceptance
  tests and protected/read-only content checks under the final hardened runner. Reconstructed
  Git metadata does not re-prove original history: original receipts and native traces supply
  those judgments. Manual reviewers inspected every selected run separately.
- **Grading isolation.** Generated code runs with restricted environment/filesystem/network
  access: macOS Seatbelt locally, Docker in Linux CI. Test shadowing, interrupted suites,
  unreadable/unsafe artifacts, timeouts, cleanup uncertainty, and immutable CLI receipts have
  focused regression coverage. These checks are not adversarial in-process attestation.

## Limits and reproduction

This measures the effect of **explicit material injection under matched host settings**.
"Without skill" means without that explicit injection, not proof that every ambient host
instruction or globally discoverable skill was absent. Host sandboxes differ. No native
installation/activation or house-rules routing is certified; safely isolating those experiments
while retaining authentication was not established, so they were not run.

Snapshots compare file contents, not all metadata or filesystem writes; Git contents and
bytecode caches are excluded. Python fixtures cannot establish broad language coverage,
realistic large-system design quality, optimal prompts, or general reliability. The original
source repository and global skill installations remain untouched by this consolidation.

Use [README.md](README.md) for command syntax and sandbox prerequisites. Source snapshots:
`9e8dd61` for cases, `615e8bd` for original house/parsing material, `683a3ca` for safety material,
and `a1aa9cd` for signature material. Historical branch commits remain accessible through
this change's public PR source history. Select the cases named above, pin the stated model,
use fresh output directories, and repeat with `--reverse-order`. The receipts provide exact
fixture, skill, runner, prompt, trace, and final-file hashes; local raw evidence is retained
but is not distributed.
