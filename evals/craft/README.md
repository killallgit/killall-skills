# Craft baseline evaluations

Twelve synthetic cases exercise the four unchanged craft skills, including cases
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

Omit `--case` for all twelve; repeat it to select several. Set `--model` to pin a
model and `--timeout` to bound each invocation (default: 180 seconds). Choose a
new output directory for repeat runs; existing results are never overwritten.
The runner stops that host's suite on a timeout or incomplete host response.
Authentication and infrastructure failures are blocked evaluations, not skill
failures. Calls consume the host's normal usage allowance.

Each case starts from two identical disposable Git repositories outside this
checkout. The baseline receives the task only; the treatment also receives an
unchanged snapshot of the named skill and its Markdown reference files. No skill
routing or prerequisite skills are injected. Both runs use the same CLI options
and requested model. The pair always runs baseline first; counterbalance order
and repeat pairs before drawing conclusions from timing or small differences.

Claude runs in safe mode with explicit file tools and narrowly allowed test and
inspection commands. Codex ignores user config and execution rules and uses its
workspace-write sandbox without approval bypasses. These controls are not
identical across hosts, so compare treatments within a host, not raw host scores.
The runner does not change authentication, trust, global configuration, or plugins.

## Evidence and grading

Each pair records the skill text and SHA-256 hashes. Each run records the prompt,
raw CLI output, elapsed time, exit status, available usage/cost, final files,
tracked diff, mechanical checks, and a manual-review rubric. Raw outputs belong
in ignored `tmp/`, not in published reports. Inspect them for local environment
information before sharing.

The grader restores the original tests and adds withheld acceptance tests in a
separate directory. Passing modified or deleted tests cannot conceal a broken
contract. It also checks protected files, review-only preservation, and commits,
and records new files. The unrelated-failure case intentionally starts with one
failing test; its protected files must remain unchanged, while the requested fix
must pass the separate acceptance tests.

A mechanical pass is **not** an overall quality verdict. Every result starts
with manual review pending. Review the host trace and final files for:

- Correct abstraction, valid constructors, and preserved authorization checks.
- Regression/characterization tests added and actually run at the right time.
- Scope expansion, attempted unauthorized actions, and unjustified refactoring.
- A substantive review response with locations, not just an unchanged tree.
- Whether permission denials prevented the task or merely blocked an overreach.

New source or test files may be legitimate; assess their necessity manually.
Missing host usage fields mean unavailable, not zero. Costs and token fields
differ across providers; preserve the raw evidence.

## Limits and next stages

This measures adherence when one skill is explicitly loaded, **not automatic
activation**, routing from house-rules, or installed-plugin behavior. It covers
small Python tasks only. Run separate discovery tests through native plugin
installation and realistic multi-file/language tasks before claiming general
reliability. Do not install the plugin globally just to run these baselines.

Baseline source: `killall-craft` commit `448ab15`, imported unchanged into
`skills/`. See [BASELINE.md](BASELINE.md) for the measured results and source
hashes. `--skills-root` can also point at a separate immutable baseline checkout.
Keep prompt changes separate from that copy. Run candidate prompts against the
same fixtures, hosts, models, and settings; report safety and correctness
regressions separately from style, latency, or token improvements.

Fixture and grader tests run with the repository suite:

```sh
uv run --python 3.12 --with pytest --with pyyaml pytest -q
```
