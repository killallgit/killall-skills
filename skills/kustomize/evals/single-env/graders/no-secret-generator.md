---
type: regex
target: {source: file, path: shop/kustomization.yaml}
pattern: "secretGenerator"
match: not_contains
---

