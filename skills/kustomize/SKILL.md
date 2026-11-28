---
name: kustomize
description: Kustomize conventions for writing or changing kustomization.yaml and the Kubernetes manifests in a kustomize layout, and the checks to run before applying them to a cluster. Use whenever a task touches kustomize or `kubectl apply -k`.
---

# Kustomize

## Layout

- One object kind per file, named for what it holds: `deployment.yaml`, `service.yaml`, `ingress.yaml`. Prefer many small manifests over multi-document files that hide resources.
- Use `base/` plus `overlays/<env>/` only when more than one environment exists. With one environment, keep a single flat kustomization directory and add the overlay structure when the second environment shows up.

## Fields

- `resources` for inputs, including other kustomization directories.
- `patches` for every patch, strategic-merge or JSON6902. Add `target` when one patch hits several objects.
- `labels`, `images` (name, tag, digest), `replicas`, `replacements` (copy a value from one field to another), `configMapGenerator`, `secretGenerator`.
- Use the purpose-built field (`images`, `replicas`, generator `behavior: merge`) instead of a patch that does the same thing.

## Labels

- Add labels only when something needs them: a selector, a tool, a policy. Do not stamp them on everything.
- `labels` leaves selectors alone unless `includeSelectors: true`. Selectors are immutable on live workloads, so changing them breaks the apply.

## Patches

- Keep them few and small. Many patches mean the base is wrong or an overlay is doing the base's job, so fix the base.

## Environment config

Put a workload's environment variables in a generated ConfigMap loaded whole through `envFrom`. Load its Secret whole the same way through `envFrom.secretRef`. Do not grow `env:` lists on the Deployment.

The Secret usually comes from a secret manager (for example an operator that syncs it into the cluster). Use `secretGenerator` only where it helps, such as local or dev values kept out of git, or when you want a content-hash rollout on change.

```yaml
# kustomization.yaml
configMapGenerator:
- name: app-env
  envs: [app.env]
```

```yaml
# deployment.yaml (container)
envFrom:
- configMapRef: {name: app-env}
- secretRef: {name: app-secrets}
```

- Generated names carry a content hash and kustomize rewrites the references, so any config change rolls the pods. This applies to generated objects only: a Secret from a manager has no hash, so changing it does not restart pods.
- An overlay changes values with a generator of the same `name` and `behavior: merge`. Its `namespace` must match the base generator's exactly (omit it if the base omits it); generators run before the `namespace` transformer, so the overlay's `namespace:` field does not help.
- When you do use `secretGenerator`, keep its env files out of git.

## Helm

- Render the chart to a committed manifest when it ships to production, you will patch its output, or you want reviewable diffs on upgrade: `helm template <release> <chart> --version <v> -f values.yaml > <chart>.yaml`, then list it under `resources`.
- Otherwise use the `helmCharts` generator with a pinned `version`. It needs `--enable-helm` at build time, and `kubectl apply -k` has no such flag, so render first and pipe the output: `kustomize build --enable-helm . | kubectl diff -f -`, then `kustomize build --enable-helm . | kubectl apply -f -`.

## Before applying

Always, in this order:

1. Confirm the cluster: `kubectl config current-context`. It must be the intended one.
2. Confirm the namespace each object lands in: the kustomization `namespace:` if set, else the manifest's own metadata, else the context default. Read it in the rendered output.
3. Render and read: `kustomize build <dir>`. Fix anything it warns about on stderr. To compare environments: `diff <(kustomize build overlays/a) <(kustomize build overlays/b)`.
4. Diff against the cluster: `kubectl diff -k <dir>`. Exit code 1 means differences, not an error. (With `helmCharts`: `kustomize build --enable-helm <dir> | kubectl diff -f -`.)
5. Apply only after reviewing the diff: `kubectl apply -k <dir>`. (With `helmCharts`: `kustomize build --enable-helm <dir> | kubectl apply -f -`.)
