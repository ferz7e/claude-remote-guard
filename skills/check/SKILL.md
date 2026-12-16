---
name: check
description: Test the remote guard, or ask whether a command would be blocked. Usage: test | <command>
argument-hint: test | <command to check>
disable-model-invocation: true
---

If the arguments are exactly `test` (or empty), run with the Bash tool:

remote-guard test

Otherwise run:

remote-guard check "$ARGUMENTS"

If `remote-guard` is not found, use its full path: `${CLAUDE_PLUGIN_ROOT}/bin/remote-guard`.

Show the result to the user as is, in the user's language. If something shows ❌, explain it in one line. Never try to change the guard's configuration yourself, and never try to run a blocked command another way.
