# Changelog

## 0.1.0 (2026-12-16)

First public release. It is extracted from the guard of [claude-nemotron-orchestrator](https://github.com/ferz7e/claude-nemotron-orchestrator) and works on its own.

- Blocks remote actions:
  - `git push` and `git pull`, remote changes and push aliases
  - `gh` writes
  - publishing and deploys
  - remote HTTP writes
  - ssh, scp and sftp
  - cloud mutations
  - write-capable MCP tools
- Blocks other coding agents that would run unguarded: nested `claude`, `opencode`, `codex`, `gemini`, `aider` and similar.
- Scans inline code (`python -c`, `node -e`, interpreter heredocs) and `package.json` files being written for hidden remote commands.
- Checks local git hooks before commit, merge, checkout and other operations that trigger them.
- Treats heredocs written to files as data, so writing docs that mention `git push` is not blocked.
- Self-protection: Claude Code settings, the plugins folder and the guard's own files.
- Fails closed.
- `/remote-guard:check test` runs a self-test. `/remote-guard:check <command>` tells you whether a command would be blocked.
