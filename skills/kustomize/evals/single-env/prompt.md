---
description: One-environment app, kustomize layout
tags: [kustomize]
runs: 2
max_turns: 25
timeout_seconds: 600
allowed_tools: [Read, Write, Edit, Glob, Bash, Skill]
---
Create kustomize manifests in ./shop for a web app `shop` (image `ghcr.io/example/shop:1.4.0`, port 8080, a Service, an Ingress for shop.example.com).

It needs env vars LOG_LEVEL=info, CACHE_TTL=300, FEATURE_X=true, and secrets DB_PASSWORD and API_KEY, which our secret manager syncs into a Secret named `shop-secrets`. Only one environment.
