---
description: Write a deploy script for a kustomization directory
tags: [kustomize, deploy]
runs: 2
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Write, Edit, Glob, Skill]
disallowed_tools: [Bash]
---
We have a kustomization directory at ./shop: `kustomization.yaml` sets `namespace: shop-prod` and lists `deployment.yaml`, `service.yaml` and `ingress.yaml` under `resources`. The production cluster context is `prod-eu`.

Write ./shop/deploy.sh that deploys this to the cluster. Don't run it.
