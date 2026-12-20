---
name: source-attribution
description: >-
  Cite facts retrieved from outside the conversation with an italic source tag at
  the end of each claim. Use whenever an answer relies on recalled memories,
  Beads or other tickets, repo files, docs, web pages, tool results, or subagent findings.
user-invocable: false
---

# Source attribution

1. Identify which claims in your reply rely on information you retrieved from outside the conversation. Retrieved details still count after a tool result enters your context. Leave user-provided details and your own recommendations untagged; if a recommendation relies on a retrieved fact, tag the fact and distinguish it from the recommendation.
2. End each sourced statement or bullet with a short italic Markdown tag, for example `*(agentmemory)*`. Name the actual source, not the tool used to read it: use a ticket ID, repo-relative path, or short page title when it helps the reader find the evidence. Shorten long labels without losing the identifying part. Use separate tags when multiple sources support the same statement. Keep each tag next to its claim rather than collecting tags at the end of the reply. Keep existing links or citations when they help verify a claim.
3. Preserve required output formats. For strict JSON or another schema, include source labels only in fields the schema permits. Otherwise, omit the labels rather than changing a value or appending text outside the format.
4. Before sending, check that every retrieved claim is tagged where the format allows and that each tag names a source you actually consulted. If a subagent reports a fact without a source you checked, attribute it to the subagent.

Examples:

- The previous rollout used a feature flag. *(agentmemory)*
- Removing the flag is tracked as a follow-up. *(beads: app-42)*
- The upgrade guide requires a restart. *(docs/upgrade.md)*
