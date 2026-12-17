---
name: check
description: Test the remote guard, show what it blocked, or ask whether a command would be blocked. Usage: test | log [N] | <command>
argument-hint: test | log [N] | <command to check>
disable-model-invocation: true
---

If the arguments are exactly `test` (or empty), run with the Bash tool:

remote-guard test

If the arguments start with `log` (for example `log` or `log 50`), run:

remote-guard log $ARGUMENTS_AFTER_LOG

(replace `$ARGUMENTS_AFTER_LOG` with the number after `log`, or leave it empty).

Otherwise run:

remote-guard check "$ARGUMENTS"

If `remote-guard` is not found, use its full path: `${CLAUDE_PLUGIN_ROOT}/bin/remote-guard`.

Show the result to the user as is, in the user's language. If something shows ❌, explain it in one line. Never try to change the guard's configuration yourself, and never try to run a blocked command another way.
