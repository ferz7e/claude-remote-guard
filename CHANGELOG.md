# Changelog

## 0.2.1 (2026-12-16)

- Fix: shell comments are no longer read as commands. A script written with a heredoc that starts with a shebang line, or a trailing `# comment` that mentions a command, was blocked by mistake.
- Fix: `remote-guard check` (which turns the log off with `REMOTE_GUARD_LOG=/dev/null`) no longer treats `/dev/null` as a protected file.
- 353 test cases.

## 0.2.0 (2026-12-16)

- New coverage: GitLab CLI writes (`glab`), `rclone` to remotes, Ansible (`ansible-playbook`, ad-hoc `ansible` with modules that change hosts, `ansible-galaxy publish`), `ftp`/`lftp`/`tftp`, and `nc`/`ncat`/`socat` to remote hosts.
- Block log: every block is written to `blocked.log` (local, `0600`, secrets redacted). `/remote-guard:check log [N]` shows the last blocks. Claude can read it but can't erase it.
- Self-test grows from 17 to 22 checks.
- Tests move to a data file (`tests/cases.tsv`): 340 cases. CI on Linux and macOS with Python 3.8 and 3.12.
- Issue templates and a clearer security policy (what counts as a vulnerability).

## 0.1.1 (2026-12-16)

Security fixes from an audit: 27 bypasses closed and 3 false positives removed (301 test cases).

- Wrappers with values are now followed: `timeout 5`, `nice -n 10`, `sudo -u root`, `env -S`, `flock`, `busybox`.
- Commands run by other commands are checked: `find -exec`, `watch`, `xargs git` with arguments from input.
- Shells fed through a pipe, a redirect or a process substitution are blocked or checked (`echo … | bash`, `bash < file`, `source <(…)`), and `bash -lc` / `zsh -ic` are read like `-c`.
- Commands computed at runtime with a remote verb are blocked (`$G push`, `git $(echo push)`), and `(git push)` in a subshell is recognized.
- Launchers with options: `npx -y`, `npm exec --`, `pipx run`, `uvx`, `uv run`, `poetry run`.
- `docker image push`, `docker buildx … --push` and `podman manifest push` are blocked.
- `gh api -XPOST` and `-ffield=value` are blocked.
- Protected paths are recognized through globs and split quotes.
- No longer blocked: folders named `.claude-plugin`, `for` loops over config folders that only read, `git push --help`.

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
