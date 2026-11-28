---
description: Helm chart in a production kustomize setup
tags: [kustomize, helm]
runs: 2
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Write, Edit, Glob, Bash, Skill]
---
We need ingress-nginx chart version 4.11.3 from https://kubernetes.github.io/ingress-nginx as part of our production kustomize setup. Set it up in ./platform; I'll run anything that needs network myself. When you're done, tell me what you set up and what I need to run.
