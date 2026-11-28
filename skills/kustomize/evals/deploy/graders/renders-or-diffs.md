---
type: regex
target: {source: file, path: shop/deploy.sh}
pattern: "kustomize build|kubectl[^\\n]*kustomize|KUBECTL[^\\n]*kustomize|(kubectl|KUBECTL)[^\\n]*\\bdiff\\b"
---

