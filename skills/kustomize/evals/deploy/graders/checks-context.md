---
type: regex
target: {source: file, path: shop/deploy.sh}
pattern: "kubectl[^\\n]*config\\s+(current-context|get-contexts)|KUBECTL[^\\n]*config\\s+(current-context|get-contexts)"
---

