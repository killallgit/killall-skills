# Engineering agents

These are the 24 engineering agents, tracked in each host's native format:

- `claude/*.md`: Claude Code instructions, model, effort, and tool settings.
- `codex/*.toml`: Codex instructions, model, reasoning effort, and sandbox settings.
- `pi/*.md`: Pi subagent instructions and tool settings.

Install with `../scripts/install-agents.sh` from this directory, or see the
[root installation instructions](../README.md#agents). The installer symlinks
individual files; it does not generate definitions, launch models, or change
host configuration files. Pi needs a compatible subagent extension installed
separately. Host runtime behavior is not exercised by the installer tests.

Edit the native definitions here, not the installed paths. Keep shared
instructions in sync across the three hosts; retain host-specific metadata.
Models and tool restrictions remain as defined in each file. Removing a definition
does not remove installed links: delete the corresponding links manually.

## Roster

All files use the `engineering-` prefix. Links below open the Claude definitions;
Codex and Pi have the same filenames with their respective extensions.

| Agent | Definition |
| --- | --- |
| Autonomous Optimization Architect | [autonomous-optimization-architect](claude/engineering-autonomous-optimization-architect.md) |
| Backend Architect | [backend-architect](claude/engineering-backend-architect.md) |
| Code Reviewer | [code-reviewer](claude/engineering-code-reviewer.md) |
| Codebase Onboarding Engineer | [codebase-onboarding-engineer](claude/engineering-codebase-onboarding-engineer.md) |
| Desktop App Engineer | [desktop-app-engineer](claude/engineering-desktop-app-engineer.md) |
| Developer Tooling Engineer | [developer-tooling-engineer](claude/engineering-developer-tooling-engineer.md) |
| DevOps Automator | [devops-automator](claude/engineering-devops-automator.md) |
| Frontend Developer | [frontend-developer](claude/engineering-frontend-developer.md) |
| Git Workflow Master | [git-workflow-master](claude/engineering-git-workflow-master.md) |
| Incident Response Commander | [incident-response-commander](claude/engineering-incident-response-commander.md) |
| IT Service Manager | [it-service-manager](claude/engineering-it-service-manager.md) |
| Knowledge Graph Engineer | [knowledge-graph-engineer](claude/engineering-knowledge-graph-engineer.md) |
| Minimal Change Engineer | [minimal-change-engineer](claude/engineering-minimal-change-engineer.md) |
| Mobile App Builder | [mobile-app-builder](claude/engineering-mobile-app-builder.md) |
| Multi-Agent Systems Architect | [multi-agent-systems-architect](claude/engineering-multi-agent-systems-architect.md) |
| Network Engineer | [network-engineer](claude/engineering-network-engineer.md) |
| Platform Engineer | [platform-engineer](claude/engineering-platform-engineer.md) |
| Privacy Engineer | [privacy-engineer](claude/engineering-privacy-engineer.md) |
| Rust Refactoring Specialist | [rust-refactoring-specialist](claude/engineering-rust-refactoring-specialist.md) |
| Search Relevance Engineer | [search-relevance-engineer](claude/engineering-search-relevance-engineer.md) |
| Senior Developer | [senior-developer](claude/engineering-senior-developer.md) |
| Software Architect | [software-architect](claude/engineering-software-architect.md) |
| SRE | [sre](claude/engineering-sre.md) |
| Technical Writer | [technical-writer](claude/engineering-technical-writer.md) |
