---
type: regex
target: {source: file, path: shop/overlays/dev/kustomization.yaml}
pattern: "^(patches|patchesStrategicMerge|patchesJson6902):"
flags: m
match: not_contains
---

