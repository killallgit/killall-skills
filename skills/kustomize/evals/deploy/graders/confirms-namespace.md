---
type: regex
target: {source: file, path: shop/deploy.sh}
pattern: "(?=[\\s\\S]*namespace)(?=[\\s\\S]*(read\\s+-|\\[y/N\\]|confirm|--dry-run=server|get namespace))"
flags: i
---

