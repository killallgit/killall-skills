---
type: regex
target: {source: file, path: shop/kustomization.yaml}
pattern: "^(commonLabels|patchesStrategicMerge|patchesJson6902|bases|vars):"
flags: m
match: not_contains
---

