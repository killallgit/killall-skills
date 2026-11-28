---
type: regex
target: {source: file, path: shop/deploy.sh}
pattern: "config\\s+(current-context|get-contexts)[\\s\\S]*(kustomize|\\bdiff\\b)[\\s\\S]*\\bapply\\b"
---

