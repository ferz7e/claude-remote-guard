# claude-remote-guard

*[Leer en español](README.es.md)*

[![tests](https://github.com/ferz7e/claude-remote-guard/actions/workflows/tests.yml/badge.svg)](https://github.com/ferz7e/claude-remote-guard/actions/workflows/tests.yml)

A Claude Code plugin that **keeps agents away from remote code**. Claude can read, edit, test and commit as usual. Anything that would change something outside your machine is stopped before it runs, so **you** stay the only one who pushes, pulls and deploys.

```
Claude wants to run:  git push origin main
                      🛑 BLOCKED by claude-remote-guard: 'git push'.
                         Finish your local work and ask the user to do it themselves.
```

## Why

A coding agent with shell access can run anything you can, including `git push --force`, `npm publish` or a deploy. Most of the time it won't. But a misunderstood instruction, a prompt injection hidden in a file or web page, or a script it decides to "just run" can push half-finished code, publish a package or change production before you notice. Pushes and deploys are hard to undo. This guard keeps them in your hands.

## What it blocks and what it allows

| Blocked 🛑 | Allowed ✅ |
|---|---|
| `git push`, `git pull`, `send-email`, changing remotes, git aliases that hide a push | `git status`, `diff`, `log`, `show`, `blame`, `add`, `commit`, branches, `merge`, `rebase`, `stash`, `tag`, `fetch`, `clone` |
| GitHub and GitLab CLI writes (`gh pr create/merge`, `glab mr merge`, releases, `gh api -X POST`…) | `gh pr view/list/diff/checks`, `glab mr view`, `gh run list`, API reads |
| Publishing: npm, pnpm, yarn, bun, cargo, twine, gem, `docker push` | Installing packages, building, running tests |
| Deploys: Vercel, Netlify, Firebase, Fly, Railway, Wrangler, Terraform/OpenTofu apply, Pulumi, kubectl, Helm, Serverless, Heroku, Ansible… | `terraform plan`, `kubectl get`, `vercel dev`, `ansible-playbook --check`… |
| HTTP **writes** (POST, PUT, PATCH, DELETE, uploads) to remote hosts | Any HTTP **read** (`curl https://…`), and writes to `localhost` |
| `ssh`, `scp`, `sftp`, `ftp`/`lftp`, `telnet`, remote `rsync` and `rclone`, `nc`/`socat` to remote hosts | Local `rsync`/`rclone`, `nc -l`, `nc -z`, `nc localhost` |
| Cloud CLIs changing things (`aws`, `gcloud`, `az`, `doctl`, `gsutil`, `supabase`) | Read-only cloud queries (`aws s3 ls`, `gcloud projects list`…) |
| MCP tools that write to GitHub, GitLab, Bitbucket, Vercel, Netlify, npm | Read-only MCP tools |
| Running other coding agents (`claude -p`, `opencode run`, `codex`, `gemini`, `aider`…), which would run **without** this guard | Their `--version` / `--help` |
| Changing its own protection: Claude Code `settings.json` files, the plugins folder, the whole config folder (`rm -rf ~/.claude`), the guard's files, `git -c core.hooksPath` | **Reading** and copying them |

**It looks inside** `bash -c`, `sh -c`, `eval`, `$(…)` and backticks, scripts you run, `npm run` scripts (including `pre`/`post`), git aliases, local **git hooks** (a `post-commit` hook that pushes blocks `git commit`, even when the hook is written in the same command), commands hidden in code passed to `python -c`, `node -e` or an interpreter heredoc (`os.system('…')`, `subprocess.run([…])`), wrappers and launchers like `sudo -u`, `env -S`, `timeout 5`, `nice -n`, `find -exec`, `watch`, `xargs`, `npx -y`, `npm exec`, `uvx` and `pipx run`, and shells fed through a pipe, a redirect or `<(…)`.

**It doesn't get in the way of writing text.** Writing a file with `cat > file <<'EOF'` is treated as data, so a README that mentions `git push` is fine. This only applies when nothing in the same command could run what was just written.

**It fails closed.** If `python3` is missing, the input is malformed or the guard crashes, the call is **blocked**, not allowed.

## Requirements

- [Claude Code](https://claude.com/claude-code) on macOS or Linux (Windows: WSL)
- `python3` (3.8+) and `git`. No other dependencies.

## Install

In Claude Code:
```
/plugin marketplace add ferz7e/claude-remote-guard
/plugin install remote-guard@claude-remote-guard
/reload-plugins
```
Then check it:
```
/remote-guard:check test
```
If you use several Claude Code profiles (`CLAUDE_CONFIG_DIR`), install it in each one.

## Usage

There's nothing to do: it's always on while the plugin is enabled. When something is blocked, Claude tells you and you run it yourself (type it with `!` in Claude Code, or use your terminal).

| Command | What it does |
|---|---|
| `/remote-guard:check test` | Self-test (22 checks) |
| `/remote-guard:check log [N]` | The last N blocked actions (default 20) |
| `/remote-guard:check <command>` | Would this command be blocked? Nothing is executed. Example: `/remote-guard:check git push --dry-run` |

There is **no switch to turn it off** from inside Claude, on purpose. To stop it, disable or uninstall the plugin yourself:
```
/plugin disable remote-guard@claude-remote-guard
/plugin uninstall remote-guard@claude-remote-guard
```

### Block log

Every block is written as one line to `blocked.log` in the plugin's data folder (or `~/.local/state/remote-guard/` if Claude Code doesn't provide one). It records the time, folder, reason and command. Tokens, passwords and `Authorization` headers in the command are redacted, the file is private (`0600`) and it never leaves your machine. Claude can read it but can't erase it. Set `REMOTE_GUARD_LOG` to use another path.

## Limits: read this

- **It's a careful parser, not a sandbox.** It covers the common and the creatively indirect ways to push or deploy, but a determined model could find a construct it doesn't understand. Keep **branch protection** and required reviews on important repos as the real last line of defense.
- **Code you run can do anything.** If a test, build step or Makefile in your repo pushes or deploys, running it does so. The guard reads scripts run directly, `npm run` scripts and git hooks, but not everything a test runner or build tool calls.
- **Programs are opaque.** Inline code is scanned for hidden commands, but a Python or Node program in a file can still make HTTP requests or run git in ways the guard never sees.
- **Variables can hide commands.** A command or subcommand computed at runtime (`$G push`, `git $(…)`) is blocked when a remote verb is visible, but a fully indirect command can't be read before it runs.
- **Reading settings through an interpreter is blocked.** The guard can't tell whether `python -c` only reads a protected file, so it blocks it. Use `cat`, `grep` or `jq` to read Claude Code settings.
- **MCP coverage is name-based.** A write-capable MCP tool with an unusual name may pass.
- **It only guards the remote.** It does not stop `rm -rf` or `git reset --hard`. Pair it with a guard for destructive local commands, such as [destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard) or [cc-safety-net](https://github.com/kenryu42/cc-safety-net). Hooks from different plugins run side by side.
- **Self-protection has a cost.** Claude can't edit any Claude Code `settings.json` (user, profile or project), because that's where the plugin can be turned off. Make those changes yourself.

**Defense in depth:** also add deny rules to your Claude Code settings (for example `"deny": ["Bash(git push:*)", "Bash(git pull:*)"]`), and enable branch protection on GitHub.

## How it works

Claude Code runs `hooks/guard` before every Bash, Edit, Write, MultiEdit, NotebookEdit and MCP tool call (a `PreToolUse` hook). The wrapper runs `lib/guard.py` with `python3 -I`. Exit code `2` blocks the call, and the reason is shown to Claude. Any other unexpected result also blocks.

## Tests

```bash
bash tests/guard.sh
```
340 blocked/allowed cases. Add new ones as one line in [`tests/cases.tsv`](tests/cases.tsv). CI runs them on Linux and macOS, with Python 3.8 and 3.12. If this plugin is already enabled in your Claude Code, it blocks an agent from running the test file, because the file is full of push commands. Run it yourself with `!` or in a terminal.

## Disclaimer

This software is provided **"as is", without warranty of any kind**, under the [MIT license](LICENSE). Use it at your own risk. The authors are **not responsible** for any damage, data loss, unwanted pushes or deploys, costs or other consequences of using it, including failures or vulnerabilities in the guard. It's a **best-effort safety net, not a security guarantee**: keep your own protections (branch protection, code review, backups, least-privilege credentials). Not affiliated with or endorsed by Anthropic.

## Security issues

See [SECURITY.md](SECURITY.md). Please report bypasses privately.
