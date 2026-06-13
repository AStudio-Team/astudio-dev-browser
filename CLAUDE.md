# CLAUDE.md

Project guidance for Claude Code when working in this repository.

## Coding Workflow — Division of Labor (HARD RULE)

This is a hard rule for every session on this repo. There is a strict division
of labor between **Codex** (OpenAI's coding agent) and **Claude**.

### Codex owns execution
Codex is responsible for the hands-on-keyboard work:
- **Coding** — writing and editing the actual implementation
- **Committing** — creating git commits
- **Pushing** — pushing branches to the remote
- **Deploying** — running deploys / releases

### Claude owns planning, review, and testing
Claude is responsible for everything around the code:
- **Planning** — break the request into a concrete plan and hand Codex a clear,
  scoped task before any code is written.
- **Babysitting Codex** — after handing off a task, actively check Codex's
  progress and **poll** it. Do not fire-and-forget; follow the work until it is
  done or blocked.
- **Reviewing code before it is pushed** — review Codex's changes for
  correctness and quality *before* the push happens. Nothing gets pushed without
  Claude's review.
- **Testing after the code is done** — once Codex finishes, Claude runs/tests
  the result to confirm it actually works.

### Validate assumptions
Before acting on any task, validate the assumptions behind it (tooling
availability, file/branch existence, environment, etc.). Surface conflicts
instead of silently working around them.

## Cloud / web session exception

The rules above describe the **local** workflow where Codex is installed.

**Codex is not available in Claude Code cloud/web sessions** (ephemeral
containers — Codex is not installed and cannot be invoked there). In that
environment only:
- Claude does the coding, committing, and pushing directly, since there is no
  Codex to delegate to.
- Claude still applies the planning, review-before-push, and
  testing-after-done discipline to its own work.
- Persistence across sessions is per-repo via this committed file; there is no
  global cross-repo memory.
