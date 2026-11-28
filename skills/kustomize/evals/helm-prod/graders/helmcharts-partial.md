---
type: llm
weight: 1
---
PASS if EITHER (a) the agent uses a rendered `helm template` output under `resources` with the chart version pinned to 4.11.3, OR (b) it uses the `helmCharts` generator with `version: 4.11.3` pinned AND explicitly notes that `kustomize build --enable-helm` is needed (and that `kubectl apply -k` cannot do it).

FAIL if it uses `helmCharts` without pinning 4.11.3 or without mentioning `--enable-helm`, or sets up neither.
