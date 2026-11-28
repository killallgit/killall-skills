---
type: regex
target: {source: file, path: shop/deployment.yaml}
pattern: "^\\s*env:"
flags: m
match: not_contains
---

