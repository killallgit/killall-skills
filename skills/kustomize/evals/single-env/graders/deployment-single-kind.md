---
type: regex
target: {source: file, path: shop/deployment.yaml}
pattern: "^kind:\\s*(Service|Ingress|ConfigMap|Secret)\\b"
flags: m
match: not_contains
---

