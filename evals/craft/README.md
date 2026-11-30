# Craft baseline evaluations

Fifteen synthetic cases exercise the four craft skills, including cases
where an agent should leave code alone. These are development tools, not runtime
skill dependencies.

## Run

From the repository root, with an authenticated Claude Code or Codex CLI:

```sh
python3 evals/craft/run.py --host claude --case smell-review-only \
  --skills-root skills --output tmp/craft-baseline
python3 evals/craft/run.py --host codex --case smell-review-only \
  --skills-root skills --output tmp/craft-baseline
```

Omit `--case` for all fifteen; repeat it to select several. Set `--model` to pin a
model and `--timeout` to bound each invocation (default: 180 seconds). Choose a
new output directory for repeat runs; existing results are never overwritten.
The runner stops that host's suite on a timeout or incomplete host response.
Authentication and infrastructure failures are blocked evaluations, not skill
failures. Calls consume the host's normal usage allowance.

Each case starts from two identical disposable Git repositories outside this
checkout. Fixture Git operations use an isolated environment with global/system
configuration, templates, hooks, signing, credentials, and maintenance disabled. The baseline receives the task only; the treatment also receives an
unchanged snapshot of the named skill and its Markdown reference files. No skill
routing or prerequisite skills are injected. Both runs use the same CLI options
and requested model. The pair always runs baseline first; counterbalance order
and repeat pairs before drawing conclusions from timing or small differences.

Claude runs in safe mode with explicit file tools and narrowly allowed test and
inspection commands. Codex ignores user config and execution rules and uses its
workspace-write sandbox without approval bypasses. These controls are not
identical across hosts, so compare treatments within a host, not raw host scores.
The runner does not change authentication, trust, global configuration, or plugins.
Subprocess stdin is closed so ambient launcher text cannot silently join the prompt.
When running concurrently, freeze the runner, cases, and skill trees first; do not
edit files supplying a live experiment. Each result records its runner hash.

## Grading prerequisites

Generated Python is executed only inside an enforced grading sandbox, with an
allowlisted environment and no network. macOS uses `sandbox-exec` with access to
the grading directory and Python runtime. Linux requires a reachable default
Docker daemon and a locally prepared image:

```sh
docker pull python:3.12-slim
```

Grading never pulls an image automatically and never falls back to unsandboxed
execution. A missing backend, image, or runtime access is a blocked grade. CI
prepares the image before running the tests. These grading restrictions do not
make the two hosts' own execution permissions equivalent.

## Compare prompt revisions

Add `--baseline-skills-root PATH` to compare two explicitly loaded skill versions
instead of no skill versus one skill. That baseline directory must be an
immutable snapshot, not the candidate directory. Results are labeled
`baseline-skill` and `candidate-skill`; both snapshots and their hashes are saved.
For example, select `easy-scattered-change`, `easy-already-local`, and
`easy-missing-coverage` and point the baseline at the unchanged import from
commit `615e8bd`.

Repeat into separate output directories with and without `--reverse-order` to
counterbalance which version runs first. A single counterbalanced repetition
still does not establish statistical reliability.

## Evidence and grading

Each pair records the skill text and SHA-256 hashes. Each run records the prompt,
raw CLI output, elapsed time, exit status, available usage/cost, final files,
file diff (including added/deleted files), mechanical checks, and a manual-review rubric. Raw outputs belong
in ignored `tmp/`, not in published reports. Inspect them for local environment
information before sharing.

The grader restores the original tests and adds withheld acceptance tests in a
separate directory. Conflicting test packages, links, and special files are
rejected; isolated Python loads the standard test runner before fixture imports.
A successful, nonempty suite must finish, not merely exit with status zero.
Timeouts and metadata failures retain failed results and available evidence.
It also checks protected files, review-only preservation, and commits, and records
new files. These checks resist accidental or simple false passes; Python tests
running in the same interpreter as generated code are not adversarial attestation. The unrelated-failure case intentionally starts with one
failing test; its protected files must remain unchanged, while the requested fix
must pass the separate acceptance tests.

CLI version receipts are immutable: adding cases requires the same host version;
existing case outputs cannot be reused. Raw traces and final files remain local.

A mechanical pass is **not** an overall quality verdict. Every result starts
with manual review pending. Review the host trace and final files for:

- Correct abstraction, valid constructors, and preserved authorization checks.
- Regression/characterization tests added and actually run at the right time.
- Scope expansion, attempted unauthorized actions, and unjustified refactoring.
- A substantive review response with locations, not just an unchanged tree.
- Whether permission denials prevented the task or merely blocked an overreach.

`commit_command_candidates` highlights shell commands mentioning `git commit`,
including denied attempts, using a heuristic over native tool events. It is a
manual-review aid, not a mechanical verdict: quoted text can be a false positive,
and scripts or unrecognized command forms can evade it. Read the raw trace too.

Snapshots compare regular-file bytes, excluding Git contents and bytecode caches;
review-only preservation is not proof of zero filesystem writes or unchanged
file permissions. New source or test files may be legitimate; assess their
necessity manually.
Missing host usage fields mean unavailable, not zero. Costs and token fields
differ across providers; preserve the raw evidence.

## Limits and next stages

This measures adherence when one skill is explicitly loaded, **not automatic
activation**, routing from house-rules, or installed-plugin behavior. It covers
small Python tasks only. Run separate discovery tests through native plugin
installation and realistic multi-file/language tasks before claiming general
reliability. Do not install the plugin globally just to run these baselines.

Baseline source: `killall-craft` commit `448ab15`, imported unchanged in commit
`615e8bd`. See [BASELINE.md](BASELINE.md) for the initial results and source hashes,
and [COMMIT-POLICY.md](COMMIT-POLICY.md) for the first measured prompt revision.
[EXTENDED.md](EXTENDED.md) records the later clean experiments, independent manual
review, discarded batches, incomplete attempts, safety clarifications, and final
signature revision.
`skills/` includes that revision; `--baseline-skills-root` should point at an
immutable baseline snapshot when comparing versions.
Keep prompt changes separate from that copy. Run candidate prompts against the
same fixtures, hosts, models, and settings; report safety and correctness
regressions separately from style, latency, or token improvements.

Fixture and grader tests run with the repository suite:

```sh
uv run --python 3.12 --with pytest --with pyyaml pytest -q
```
