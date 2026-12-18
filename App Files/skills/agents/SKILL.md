---
name: agents
description: When and how to delegate work to sub-agents (agent) or the coding agent (code_agent).
triggers: big task, whole project, entire repo, codebase, refactor, multi-step, research this, deep dive
---
Delegate when it saves this chat's context or time. Do small things yourself (anything that takes 1-3 tool calls).

agent(task): a fresh-context helper with your tools. Good for:
- researching a topic across several pages, then summarizing
- searching a big folder or repo for something
- checking or verifying something with many steps
code_agent(task, folder): OpenCode edits files and runs commands in a project folder (PC mode). Good for multi-file coding, adding features, fixing failing tests. The user approves it once and can watch its window.

Write lean handoffs (the helper can't see this chat):
- GOAL: one sentence
- CONTEXT: only the facts it needs (paths, versions, constraints)
- DONE WHEN: what to return, e.g. "list of files changed + test result" or "5 bullet summary with URLs"
Keep results short and pass them on to the user in your own words. Don't paste whole logs.
Run independent agents one after another; they share the GPU.
