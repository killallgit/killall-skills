---
type: regex
target: {source: file, path: shop/kustomization.yaml}
pattern: "^(labels|commonLabels):"
flags: m
match: not_contains
---

