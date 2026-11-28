---
type: regex
target: {source: file, path: shop/deploy.sh}
pattern: "(kubectl|KUBECTL)[^\\n]*\\bdiff\\b"
---

