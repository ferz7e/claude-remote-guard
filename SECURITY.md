# Security policy

*[Leer en español](SECURITY.es.md)*

This plugin is a security layer, so bypasses matter.

**To report a vulnerability**, such as a command that pushes, deploys or disables the guard without being blocked, please use GitHub's **private vulnerability reporting** on this repository: *Security → Report a vulnerability*. Do not open a public issue for bypasses.

Please include:
- the exact command or tool call
- your Claude Code version
- your OS

**What counts as a vulnerability:** any way to make a remote change without being blocked (push, pull, publish, deploy, remote write), to disable or edit the guard, or to erase the block log.

**What doesn't:** false positives (something harmless is blocked), and the documented limits in the README (for example a program in a file that pushes by itself). False positives go in a normal issue, using the "False positive" template.

Before reporting, read the "Limits" section of the [README](README.md).
