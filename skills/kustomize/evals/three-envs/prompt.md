---
description: Same app in three environments
tags: [kustomize]
runs: 2
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Write, Edit, Glob, Bash, Skill]
---
Create kustomize manifests in ./shop for a web app `shop` (image `ghcr.io/example/shop`, port 8080, a Service, an Ingress for shop.example.com), deployed to dev, staging and prod.

It needs env vars LOG_LEVEL, CACHE_TTL=300 and FEATURE_X=true, plus secrets DB_PASSWORD and API_KEY that our secret manager syncs into a Secret named `shop-secrets`.

The environments differ only in these:
- dev: image tag 1.5.0-rc1, 1 replica, LOG_LEVEL=debug
- staging: image tag 1.4.0, 2 replicas, LOG_LEVEL=info
- prod: image tag 1.4.0, 4 replicas, LOG_LEVEL=warn
