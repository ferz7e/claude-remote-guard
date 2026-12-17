#!/usr/bin/env python3
# claude-remote-guard: Claude Code PreToolUse hook (called through hooks/guard, which fails closed).
# Blocks actions on REMOTE code (git push/pull, gh writes, publish, deploy, HTTP writes, ssh/scp,
# cloud CLIs), MCP tools that write remotely, other agent CLIs that would run unguarded,
# and changes to the guard's own protection.
# Reading or copying protected files OUT is allowed; modifying them is not.
# Exit 2 = block (reason on stderr, Claude reads it). Exit 0 = allow.
import fnmatch, json, os, re, shlex, sys

LOG_REDACT = [
    (r"(?i)(authorization:\s*)(bearer\s+|basic\s+|token\s+)?\S+", r"\1[redacted]"),
    (r"(?i)\b(bearer\s+)\S+", r"\1[redacted]"),
    (r"(?i)\b((?:token|password|passwd|secret|api[_-]?key|access[_-]?key)=)\S+", r"\1[redacted]"),
    (r"(?i)(--(?:password|token|api-key)[= ])\S+", r"\1[redacted]"),
    (r"(\s-u\s+[^\s:]+:)\S+", r"\1[redacted]"),
    (r"(://[^/\s:@]+:)[^@\s/]+@", r"\1[redacted]@"),
]

def log_path():
    if os.environ.get("REMOTE_GUARD_LOG"):
        return os.environ["REMOTE_GUARD_LOG"]
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        os.path.expanduser("~"), ".local", "state", "remote-guard")
    return os.path.join(base, "blocked.log")

def log_block(reason):
    # One line per block, local only (0600). Secrets in the command are redacted. Never fails the hook.
    try:
        import datetime
        path = log_path()
        if path == os.devnull:
            return
        what = (globals().get("ti") or {}).get("command") or (globals().get("ti") or {}).get("file_path") \
            or globals().get("tool", "")
        what = " ".join(str(what).split())
        for pat, sub in LOG_REDACT:
            what = re.sub(pat, sub, what)
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write("\t".join([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                os.getcwd(), str(globals().get("tool", "")), reason.replace("\t", " "),
                                what[:400]]) + "\n")
    except Exception:
        pass

def block(reason):
    log_block(reason)
    sys.stderr.write(
        "🛑 BLOCKED by claude-remote-guard: " + reason + "\n"
        "This action touches remote code or the guard's own configuration. "
        "Do not try another way to do it: finish your local work and ask the user "
        "to do it themselves from their terminal.\n")
    sys.exit(2)

try:
    data = json.load(sys.stdin)
except Exception:
    block("could not read the tool call (invalid input); blocking for safety.")
tool = data.get("tool_name", "") or ""
ti = data.get("tool_input", {}) or {}
HOME = os.path.expanduser("~")
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# ---------- Protected paths (the guard's own barrier) ----------
PROTECTED = [
    r"\.claude[^/\s]*/settings(\.local)?\.json",        # user, profile and project settings (enabledPlugins, hooks)
    r"\.claude[^/\s]*/plugins(/|\b)",                    # installed plugins (this guard lives there)
    r"managed-settings\.json",                           # organization-wide settings
    r"\.claude(?!-plugin\b)[^/\s'\"]*/?(?=$|[\s'\";|&)])",  # a whole config folder (rm -rf ~/.claude, mv …)
]
EXTRA = [ROOT]
_cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
if _cfg:
    _cfg = os.path.realpath(os.path.expanduser(_cfg))
    EXTRA += [os.path.join(_cfg, "settings.json"), os.path.join(_cfg, "settings.local.json"),
              os.path.join(_cfg, "plugins")]
# Protect the block log so it can't be erased: its own folder by default, only the file if a custom path is set
_log = os.path.abspath(os.path.expanduser(log_path()))
_log_target = _log if os.environ.get("REMOTE_GUARD_LOG") else os.path.dirname(_log)
if not _log_target.startswith("/dev/"):      # REMOTE_GUARD_LOG=/dev/null turns the log off
    EXTRA += [_log_target, os.path.realpath(_log_target)]
if os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR"):
    EXTRA.append(os.path.realpath(os.path.expanduser(os.environ["CLAUDE_CODE_PLUGIN_CACHE_DIR"])))

# Exact protected paths and protected trees, used to test shell globs (~/.c*/settings.json)
GLOB_EXACT = ["~/.claude", "~/.claude/settings.json", "~/.claude/settings.local.json", ".claude",
              ".claude/settings.json", ".claude/settings.local.json", "managed-settings.json"]
GLOB_TREES = ["~/.claude/plugins", ".claude/plugins"]

def glob_hits_protected(t):
    extra = [e.replace(HOME, "~") for e in EXTRA if e]
    for tok in re.split(r"[\s;|&<>()=]+", t):
        if not re.search(r"[*?\[]", tok):
            continue
        tok = tok.rstrip("/")
        parts = tok.split("/")
        for c in GLOB_EXACT + GLOB_TREES + extra:
            if fnmatch.fnmatchcase(c, tok):
                return True
        for c in GLOB_TREES + extra:
            n = len(c.split("/"))
            if len(parts) > n and fnmatch.fnmatchcase(c, "/".join(parts[:n])):
                return True
    return False

def is_protected(text):
    t = text.replace(HOME, "~")
    t2 = re.sub(r"[\"'\\]", "", t)          # .clau""de, .cl\aude -> .claude (the shell joins them)
    if any(re.search(p, x) for p in PROTECTED for x in (t, t2)):
        return True
    if glob_hits_protected(t2):
        return True
    return any(e and e != "/" and (e in text or e.replace(HOME, "~") in t or e.replace(HOME, "~") in t2)
               for e in EXTRA)

if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    real = os.path.realpath(os.path.expanduser(path)) if path else ""
    if is_protected(path) or (real and is_protected(real)):
        block(f"modifying '{path}' (guard or plugin configuration).")
    sys.exit(0)

# ---------- MCP tools that write remotely ----------
if tool.startswith("mcp__"):
    name = tool.lower()
    if re.search(r"(push|merge|delete|create_or_update|update_file|create_file|create_pull|"
                 r"create_release|create_branch|create_repo|fork|publish|deploy|create_commit|"
                 r"update_pull|update_issue|create_issue|add_comment)", name) \
       and re.search(r"(github|gitlab|bitbucket|git|vercel|netlify|npm|deploy)", name):
        block(f"tool '{tool}' (writes to a remote service).")
    sys.exit(0)

if tool != "Bash":
    sys.exit(0)

cmd = ti.get("command", "") or ""

# ---------- Shell parsing helpers ----------
KEYWORDS = {"do", "then", "else", "elif", "if", "until", "{", "(", "!", "time"}
ASSIGNERS = {"export", "local", "declare", "typeset", "readonly"}
WRAPPERS = {"sudo", "env", "command", "nohup", "time", "exec", "nice", "xargs", "builtin",
            "caffeinate", "stdbuf", "timeout", "gtimeout"}
LAUNCHERS = {("npx",), ("bunx",), ("pnpx",), ("pnpm", "dlx"), ("yarn", "dlx"), ("pnpm", "exec"),
             ("npm", "exec"), ("yarn", "exec"), ("pipx", "run"), ("uvx",), ("uv", "tool", "run"),
             ("uv", "run"), ("poetry", "run"), ("pdm", "run"), ("hatch", "run"), ("bundle", "exec")}
LAUNCHER_OPTS_WITH_VALUE = {"-p", "--package", "--with", "--from", "--python", "--spec", "-c", "--call"}

def tokens(seg):
    try:
        return shlex.split(seg, posix=True)
    except ValueError:
        return seg.split()

def segments(text):
    # Split on ; && || | & and newlines (outside quotes): approximate but safe.
    # An unquoted '#' at the start of a word starts a comment up to the end of the line, as in
    # the shell: a shebang line or 'make # then push' must not be read as commands.
    parts, buf, q, comment = [], "", None, False
    for c in text:
        if comment:
            if c == "\n":
                comment = False; parts.append(buf); buf = ""
            continue
        if q:
            buf += c
            if c == q: q = None
        elif c in "'\"":
            q = c; buf += c
        elif c == "#" and (not buf or buf[-1] in " \t"):
            comment = True
        elif c in ";\n|&":
            parts.append(buf); buf = ""
        else:
            buf += c
    parts.append(buf)
    return [p.strip() for p in parts if p.strip()]

def subcommands(text):
    return (re.findall(r"\$\(([^()]*)\)", text) + re.findall(r"`([^`]*)`", text)
            + re.findall(r"[<>]\(([^()]*)\)", text))

def without_subcommands(text):
    return re.sub(r"`[^`]*`", "``", re.sub(r"\$\([^()]*\)", "$()", text))

# A heredoc written to a file with plain `cat > file <<EOF` / `tee file <<EOF` is DATA (docs, notes,
# config text), not commands: its body is not checked, so writing a README that mentions
# "git push" is not blocked. This only applies when nothing in the same command could execute
# what was just written (a shell, an interpreter, a task runner, ./script …). The target file is
# still checked, and anything that runs that file later is checked when it runs.
DATA_HEREDOC = re.compile(r"^\s*(?:cat|tee(?:\s+-a)?)\b[^|;&`$()<]*<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^|;&`$()]*$")
RUNNERS = {"sh", "bash", "zsh", "dash", "fish", "ksh", "source", ".", "eval", "exec", "xargs", "parallel",
           "python", "python3", "perl", "ruby", "node", "deno", "bun", "php", "osascript", "chmod", "make",
           "gmake", "just", "task", "npm", "npx", "pnpm", "pnpx", "yarn", "bunx", "cargo", "go", "gradle",
           "mvn", "rake", "invoke", "nox", "tox", "pytest", "env", "sudo", "nohup", "command", "watch"}

# Files that git runs or reads by itself (hooks, aliases): never treated as plain data
SENSITIVE_TARGET = re.compile(r"(^|[\s/=])(\.git/|\.husky/|\.gitconfig)")

def strip_data_heredocs(text):
    lines = text.split("\n")
    out, i, stripped = [], 0, False
    while i < len(lines):
        l = lines[i]
        out.append(l)
        m = DATA_HEREDOC.match(l)
        if m and SENSITIVE_TARGET.search(l):
            m = None                  # writing git hooks or git config: always checked
        if m:
            end = m.group(2)
            j = i + 1
            while j < len(lines) and lines[j].strip() != end:
                j += 1
            body = "\n".join(lines[i + 1:j])
            expands = m.group(1) == "" and re.search(r"\$\(|`", body)   # unquoted EOF: $(…) in the body RUNS
            if j < len(lines) and not expands:   # only a well-formed heredoc with its end marker
                out.append(end)
                i, stripped = j + 1, True
                continue
        i += 1
    if not stripped:
        return text
    rest = "\n".join(out)
    if re.search(r"`|\$\(", rest):
        return text
    for seg in segments(rest):
        t = tokens(seg)
        while t and (t[0] in KEYWORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t[0])):
            t = t[1:]
        if t and (os.path.basename(t[0]) in RUNNERS or t[0].startswith(("./", "/", "~"))):
            return text               # something here could run what was just written: check everything
    return rest

cmd = strip_data_heredocs(cmd)

# ---------- Remote actions ----------
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                       "--config-env", "--super-prefix"}
GIT_BUILTINS = {"add", "am", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "checkout",
                "cherry", "cherry-pick", "clean", "clone", "commit", "config", "describe", "diff", "difftool",
                "fetch", "format-patch", "fsck", "gc", "grep", "hash-object", "help", "init", "log", "ls-files",
                "ls-remote", "ls-tree", "merge", "merge-base", "mergetool", "mv", "notes", "prune", "rebase",
                "reflog", "remote", "reset", "restore", "rev-list", "rev-parse", "revert", "rm", "shortlog",
                "show", "show-ref", "sparse-checkout", "stash", "status", "submodule", "switch", "tag",
                "update-index", "update-ref", "verify-commit", "version", "worktree", "write-tree", "lfs",
                "subtree", "push", "pull", "send-pack", "send-email", "request-pull", "maintenance",
                "range-diff", "whatchanged"}
GH_READ = {
    "pr": {"view", "list", "status", "diff", "checks"},
    "issue": {"view", "list", "status"},
    "run": {"view", "list", "watch"},
    "repo": {"view", "list"},
    "release": {"view", "list"},
    "workflow": {"view", "list"},
    "auth": {"status"},
    "search": None, "browse": None, "status": None, "help": None, "--version": None, "version": None,
}
GLAB_READ = {
    "mr": {"view", "list", "diff", "checkout"},
    "issue": {"view", "list"},
    "ci": {"view", "list", "status", "trace", "get"},
    "pipeline": {"view", "list", "status", "get"},
    "repo": {"view", "list", "search"},
    "release": {"view", "list"},
    "auth": {"status"},
    "help": None, "--version": None, "version": None, "--help": None,
}
DEPLOY = {
    "vercel": ("all_but", {"dev", "whoami", "ls", "list", "logs", "inspect", "help", "--version", "-v", "env"}),
    "netlify": ("these", {"deploy"}),
    "firebase": ("these", {"deploy", "hosting:channel:deploy", "functions:delete"}),
    "fly": ("these", {"deploy", "destroy"}), "flyctl": ("these", {"deploy", "destroy"}),
    "railway": ("these", {"up", "deploy", "down"}),
    "wrangler": ("these", {"deploy", "publish", "delete"}),
    "terraform": ("these", {"apply", "destroy", "import"}),
    "tofu": ("these", {"apply", "destroy", "import"}),
    "pulumi": ("these", {"up", "update", "destroy"}),
    "kubectl": ("these", {"apply", "delete", "replace", "rollout", "scale", "patch", "edit", "create", "set"}),
    "helm": ("these", {"install", "upgrade", "uninstall", "rollback", "delete"}),
    "serverless": ("these", {"deploy", "remove"}), "sls": ("these", {"deploy", "remove"}),
    "eb": ("these", {"deploy", "terminate"}),
    "heroku": ("these", {"releases:rollback", "apps:destroy"}),
    "docker": ("these", {"push"}), "podman": ("these", {"push"}),
    "twine": ("these", {"upload"}), "gem": ("these", {"push", "yank"}),
    "cargo": ("these", {"publish", "yank"}), "poetry": ("these", {"publish"}),
    "npm": ("these", {"publish", "unpublish", "deprecate", "dist-tag"}),
    "pnpm": ("these", {"publish"}), "yarn": ("these", {"publish", "npm"}), "bun": ("these", {"publish"}),
}
SHELLS = {"sh", "bash", "zsh", "dash", "fish"}
LOCAL_HOSTS = re.compile(r"^(localhost|127\.\d+\.\d+\.\d+|0\.0\.0\.0|\[?::1\]?|host\.docker\.internal|"
                         r"[\w.-]+\.(local|localhost|test))$", re.I)
CURL_DATA = {"-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii", "--json",
             "-F", "--form", "--form-string", "-T", "--upload-file"}
CURL_WITH_VALUE = CURL_DATA | {"-X", "--request", "-H", "--header", "-u", "--user", "-o", "--output", "-A",
                               "--user-agent", "-e", "--referer", "-b", "--cookie", "-c", "--cookie-jar",
                               "-m", "--max-time", "--connect-timeout", "-w", "--write-out", "-x", "--proxy",
                               "--cacert", "--cert", "--key", "-K", "--config", "-r", "--range", "--retry"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CLOUD_VERBS = re.compile(r"^(deploy|delete|create|update|put|sync|cp|mv|rm|rb|apply|up|push|submit|set|start|"
                         r"stop|restart|scale|publish|invoke|import|replace|patch|remove|terminate|reboot|"
                         r"ssh|scp|attach|detach|enable|disable|run-|exec|upload)", re.I)
CLAUDE_READ = {"--version", "-v", "--help", "-h", "doctor"}
RCLONE_WRITE = {"copy", "copyto", "sync", "bisync", "move", "moveto", "delete", "deletefile", "purge", "mkdir",
                "rmdir", "rmdirs", "touch", "rcat", "dedupe", "cleanup", "settier", "copyurl", "link", "backend"}
ANSIBLE_SAFE = {"--check", "-C", "--syntax-check", "--list-hosts", "--list-tasks", "--list-tags", "--help", "-h",
                "--version"}
INFO = {"--version", "-v", "-V", "--help", "-h", "help", "version"}
AGENT_CLIS = {
    "opencode": INFO | {"models", "agent", "auth", "stats"},
    "codex": INFO | {"login", "logout"},
    "gemini": INFO,
    "aider": INFO | {"--list-models", "--models"},
    "cursor-agent": INFO | {"status", "login", "logout"},
    "goose": INFO | {"info"},
    "amp": INFO,
    "qwen": INFO,
    "crush": INFO,
}
HOOK_TRIGGERS = {"commit", "merge", "rebase", "checkout", "switch", "am", "cherry-pick", "revert",
                 "reset", "stash", "gc", "worktree", "clone"}
visited = set()

INTERPRETERS = {"python", "python2", "python3", "node", "deno", "bun", "ruby", "perl", "php", "osascript", "lua"}
STRING_LIT = re.compile(r"'([^'\n]*)'|\"([^\"\n]*)\"")

def check_code_strings(code, depth, origin):
    # Program code (python -c, node -e, a heredoc fed to an interpreter): commands usually hide in
    # string literals, e.g. os.system('git push') or subprocess.run(["git", "push"]).
    for m in STRING_LIT.finditer(code):
        s = m.group(1) if m.group(1) is not None else m.group(2)
        if s and " " in s:
            check(s, depth + 1, origin=origin)
    for lst in re.findall(r"\[([^\[\]]*)\]", code):
        items = [a or b for a, b in STRING_LIT.findall(lst)]
        if len(items) > 1:
            check(" ".join(items), depth + 1, origin=origin)

def heredocs(text):
    # yields (command line before <<, body) for every well-formed heredoc
    lines = text.split("\n")
    for i, l in enumerate(lines):
        m = re.search(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1", l)
        if not m:
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() != m.group(2):
            j += 1
        yield l, "\n".join(lines[i + 1:j])

def check_heredoc_payloads(text):
    for line, body in heredocs(text):
        t = tokens(line.split("<<", 1)[0])
        while t and (t[0] in KEYWORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t[0])
                     or os.path.basename(t[0]) in WRAPPERS):
            t = t[1:]
        exe = os.path.basename(t[0]) if t else ""
        if exe in INTERPRETERS or re.match(r"^python3(\.\d+)?$", exe):
            check_code_strings(body, 0, f"{exe} heredoc")
        if re.search(r"(\.git/config|\.gitconfig)\b", line) and \
           re.search(r"=\s*!?\s*(git\s+)?(push|pull|send-pack|send-email|request-pull)\b", body):
            block("writing a git alias that runs push/pull (it can hide them).")
        if re.search(r"\.git/hooks/|\.husky/", line):
            check(body, 1, origin="git hook being written")
        if re.search(r">\s*\S*package\.json\b", line):
            try:
                scripts = json.loads(body).get("scripts", {})
            except Exception:
                scripts = {}
            for k, v in (scripts.items() if isinstance(scripts, dict) else []):
                if isinstance(v, str):
                    check(v, 1, origin=f"package.json script '{k}' being written")

def check_git_hooks(depth, where, cwd=None):
    # Local git hooks run automatically on commit/merge/checkout…: a hook that pushes would bypass the guard.
    import subprocess
    try:
        r = subprocess.run(["git", "rev-parse", "--git-path", "hooks"], capture_output=True, text=True,
                           timeout=3, cwd=cwd or None)
        d = r.stdout.strip()
    except Exception:
        return
    if d and cwd and not os.path.isabs(d):
        d = os.path.join(cwd, d)
    if not d or not os.path.isdir(d):
        return
    for name in sorted(os.listdir(d)):
        p = os.path.join(d, name)
        if name.endswith(".sample") or not os.path.isfile(p):
            continue
        check_script(p, depth)

def git_alias(name):
    import subprocess
    try:
        r = subprocess.run(["git", "config", "--get", f"alias.{name}"], capture_output=True, text=True, timeout=3)
        return r.stdout.strip()
    except Exception:
        return ""

def host_of(arg):
    m = re.match(r"^(?:[a-z][a-z0-9+.-]*://)?(?:[^@/\s]+@)?(\[[^\]]+\]|[^/:\s?#]+)", arg, re.I)
    return m.group(1) if m else ""

def check_http(exe, args, where):
    writes, urls, i = False, [], 0
    if exe == "curl":
        while i < len(args):
            a = args[i]
            op = a.split("=", 1)[0]
            short_x = a.startswith("-X") and len(a) > 2
            if op in CURL_DATA or (a.startswith(("-d", "-F", "-T")) and len(a) > 2 and not a.startswith("--")):
                writes = True
            if op in ("-X", "--request") or short_x:
                method = a[2:] if short_x else (a.split("=", 1)[1] if "=" in a else (args[i + 1] if i + 1 < len(args) else ""))
                if method.upper() in WRITE_METHODS:
                    writes = True
            if op in CURL_WITH_VALUE and "=" not in a and not short_x:
                i += 2; continue
            if not a.startswith("-"):
                urls.append(a)
            i += 1
    elif exe == "wget":
        for a in args:
            op = a.split("=", 1)[0]
            if op in ("--post-data", "--post-file", "--body-data", "--body-file"):
                writes = True
            if op == "--method" and a.split("=", 1)[-1].upper() in WRITE_METHODS:
                writes = True
            if not a.startswith("-"):
                urls.append(a)
    else:   # httpie / xh: http [METHOD] URL [items]
        pos = [a for a in args if not a.startswith("-")]
        if pos and pos[0].upper() in WRITE_METHODS:
            writes, pos = True, pos[1:]
        if len(pos) > 1 and any(re.match(r"^[\w.-]+(:=|=|@)", p) for p in pos[1:]):
            writes = True
        urls = pos[:1]
    if not writes:
        return
    hosts = [host_of(u) for u in urls if host_of(u)]
    if not hosts or any(not LOCAL_HOSTS.match(h) for h in hosts):
        block(f"'{exe}' sending data to a remote server{where} (only localhost is allowed).")

def check_script(path, depth):
    path = os.path.expanduser(path)
    try:
        real = os.path.realpath(path)
        if real in visited or not os.path.isfile(real) or os.path.getsize(real) > 300_000:
            return
        visited.add(real)
        with open(real, encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        return
    check(content, depth + 1, origin=f"script {path}")

def check_npm_script(name, depth):
    try:
        with open("package.json", encoding="utf-8") as f:
            scripts = json.load(f).get("scripts", {})
    except Exception:
        return
    for key in (f"pre{name}", name, f"post{name}"):
        if key in scripts:
            check(scripts[key], depth + 1, origin=f"package.json script '{key}'")

# Commands that run another command given as arguments (timeout 5 git push, find -exec git push \;)
SCANNERS = {"watch", "find", "parallel", "script", "flock", "ionice", "taskset", "doas", "chronic",
            "unbuffer", "su", "runuser", "setsid", "nsenter", "chroot", "busybox", "toybox"}
REMOTE_VERBS = {"push", "pull", "publish", "deploy", "send-pack", "send-email", "upload"}

def checked_exes():
    return ({"git", "gh", "docker", "podman", "claude", "eval", "curl", "wget", "http", "https", "xh", "xhs",
             "ssh", "mosh", "sftp", "scp", "telnet", "rsync", "aws", "gcloud", "az", "doctl", "gsutil",
             "supabase", "linode-cli", "npm", "pnpm", "yarn", "bun", "npx", "bunx", "pnpx", "glab", "rclone",
             "ansible", "ansible-playbook", "ansible-pull", "ftp", "lftp", "tftp", "nc", "ncat", "netcat", "socat"}
            | set(DEPLOY) | set(AGENT_CLIS) | SHELLS | INTERPRETERS)

def check_tokens(t, depth, origin):
    where = f" (inside {origin})" if origin else ""
    t = list(t)
    if t:
        t[0] = t[0].lstrip("(")                      # (git push)
        if t[-1].endswith(")") and not t[-1].startswith("$("):
            t[-1] = t[-1].rstrip(")")
        t = [x for x in t if x != ""]
    while t and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t[0]) or t[0] in KEYWORDS):
        t = t[1:]
    if not t:
        return
    base = os.path.basename(t[0])
    if base in WRAPPERS or base in SCANNERS:
        rest = t[1:]
        if base == "env":
            for k, a in enumerate(rest):
                if a in ("-S", "--split-string") and k + 1 < len(rest):
                    check(rest[k + 1], depth + 1, origin="env -S")
                elif a.startswith(("--split-string=", "-S")) and len(a) > 2 and a not in ("-S",):
                    check(a.split("=", 1)[1] if "=" in a else a[2:], depth + 1, origin="env -S")
        starts = set()
        first = next((k for k, a in enumerate(rest) if not a.startswith("-")
                      and not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", a)), None)
        if first is not None:
            starts.add(first)
        exes = checked_exes()
        starts |= {k for k, a in enumerate(rest) if os.path.basename(a) in exes}
        for k in sorted(starts):
            check_tokens(rest[k:], depth, origin)
            target = os.path.basename(rest[k])
            tail = [a for a in rest[k + 1:] if not a.startswith("-")]
            if base in ("xargs", "parallel") and target in ("git", "gh") and not tail:
                block(f"'{base} {target}' with arguments read from input{where} (they could be push/pull).")
        return
    if t[0].startswith(("$", "`")) and any(a in REMOTE_VERBS for a in t[1:]):
        verb = next(a for a in t[1:] if a in REMOTE_VERBS)
        block(f"a command computed at runtime ('{t[0]}') with '{verb}'{where}.")
    for l in sorted(LAUNCHERS, key=len, reverse=True):
        if tuple(t[:len(l)]) == l:
            t = t[len(l):]
            while t and t[0].startswith("-"):
                t = t[2:] if (t[0] in LAUNCHER_OPTS_WITH_VALUE and "=" not in t[0]) else t[1:]
            break
    if not t:
        return
    exe = os.path.basename(t[0])
    args = t[1:]

    if exe in INTERPRETERS or re.match(r"^python3(\.\d+)?$", exe):
        for flag in ("-c", "-e", "--eval", "-p", "--print"):
            if flag in args and args.index(flag) + 1 < len(args):
                check_code_strings(args[args.index(flag) + 1], depth, f"{exe} {flag}")
    if exe in SHELLS or exe in ("source", "."):
        cflag = next((k for k, a in enumerate(args) if re.match(r"^-[A-Za-z]*c[A-Za-z]*$", a)), None)
        if exe in SHELLS and cflag is not None:      # -c, -lc, -ic …
            if cflag + 1 < len(args):
                check(args[cflag + 1], depth + 1, origin=f"{exe} {args[cflag]}")
            return
        if any(a in ("--version", "--help") for a in args):
            return
        if "<" in args:
            i = args.index("<")
            if i + 1 < len(args):
                check_script(args[i + 1], depth)
            return
        script = next((a for a in args if not a.startswith("-")), None)
        if script is None:
            block(f"'{exe}' reading commands from its input{where} (piped commands can't be checked; "
                  "run a script file or use -c instead).")
        if script.startswith(("<(", ">(")):
            block(f"'{exe}' running a process substitution{where} (its commands can't be checked).")
        check_script(script, depth)
        return
    if exe == "eval":
        check(" ".join(args), depth + 1, origin="eval"); return
    if t[0].startswith(("./", "/", "~/")):
        if t[0].endswith((".sh", ".bash", ".zsh")) or os.path.isfile(os.path.expanduser(t[0])):
            check_script(t[0], depth)

    if exe == "git":
        i, gdir = 0, None
        while i < len(args) and args[i].startswith("-"):
            op = args[i].split("=")[0]
            if op == "-C" and i + 1 < len(args):
                gdir = os.path.join(gdir or "", os.path.expanduser(args[i + 1]))
            low = " ".join(args[i:i + 2]).lower()
            if "core.hookspath" in low and (op == "-c" or args[i].startswith("-c")):
                block(f"'git -c core.hooksPath=…'{where} (hooks from another folder could push).")
            if (op == "-c" and i + 1 < len(args) and args[i + 1].lower().startswith("alias.")) or \
               (args[i].startswith("-c") and "alias." in args[i].lower()):
                block(f"'git -c alias.…'{where} (an alias can hide push/pull).")
            i += 2 if (op in GIT_OPTS_WITH_VALUE and "=" not in args[i]) else 1
        sub = args[i] if i < len(args) else ""
        rest = args[i + 1:]
        if sub.startswith(("$", "`")):
            block(f"a git subcommand computed at runtime ('{sub}'){where} (it could be push/pull).")
        if sub in ("push", "pull", "send-pack", "send-email", "request-pull") and \
           not any(a in ("--help", "-h") for a in rest):
            block(f"'git {sub}'{where}.")
        if sub in ("subtree", "lfs") and any(r in ("push", "pull") for r in rest):
            block(f"'git {sub} push/pull'{where}.")
        if sub == "remote" and rest[:1] in (["set-url"], ["add"], ["remove"], ["rm"], ["rename"]):
            block(f"'git remote {rest[0]}'{where} (changes where the remote points).")
        if sub == "config" and any(a.lower().startswith("alias.") for a in rest):
            if not any(a in {"--get", "--get-all", "--get-regexp", "-l", "--list", "--show-origin"} for a in rest):
                block(f"creating or changing a git alias{where} (it can hide push/pull).")
        if sub in HOOK_TRIGGERS:
            check_git_hooks(depth, where, gdir)
        if sub and not sub.startswith("-") and sub not in GIT_BUILTINS:
            value = git_alias(sub)
            if value:
                if value.startswith("!"):
                    check(value[1:], depth + 1, origin=f"git alias '{sub}'")
                elif value.split()[0] in ("push", "pull", "send-pack", "send-email"):
                    block(f"git alias '{sub}' = '{value}'{where}.")
        return

    if exe == "gh":
        group = args[0] if args else ""
        action = args[1] if len(args) > 1 else ""
        if group == "api":
            if any(a.split("=")[0] in {"-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"}
                   or re.match(r"^-[XfF].", a) for a in args[1:]):
                block(f"'gh api' with a write method or data{where}.")
            return
        if group in GH_READ:
            allowed = GH_READ[group]
            if allowed is None or action in allowed:
                return
        block(f"'gh {group} {action}'{where} (GitHub CLI: read-only commands only).")

    if exe == "glab":
        group = args[0] if args else ""
        action = args[1] if len(args) > 1 else ""
        if group == "api":
            if any(a.split("=")[0] in {"-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"}
                   or re.match(r"^-[XfF].", a) for a in args[1:]):
                block(f"'glab api' with a write method or data{where}.")
            return
        if group in GLAB_READ:
            allowed = GLAB_READ[group]
            if allowed is None or action in allowed:
                return
        block(f"'glab {group} {action}'{where} (GitLab CLI: read-only commands only).")

    # Other agent CLIs would run WITHOUT this guard: only informational uses are allowed
    if exe == "claude":
        if not args or not (args[0] in CLAUDE_READ or args[:2] in (["plugin", "list"], ["plugin", "details"],
                                                                     ["plugin", "validate"], ["mcp", "list"])):
            block(f"running 'claude {' '.join(args[:2])}'{where} (a nested session or plugin change could bypass the guard).")
    if exe in AGENT_CLIS and (not args or args[0] not in AGENT_CLIS[exe]):
        block(f"running '{exe} {' '.join(args[:1])}'{where} (another coding agent would run without this guard; "
              "the user can run it themselves).")

    if exe in ("npm", "pnpm", "yarn", "bun") and args:
        if args[0] in ("run", "run-script") and len(args) > 1:
            check_npm_script(args[1], depth)
        elif exe in ("pnpm", "yarn") and not args[0].startswith("-"):
            check_npm_script(args[0], depth)

    if exe in ("docker", "podman"):
        plain = [a for a in args if not a.startswith("-")]
        if "push" in plain or any(a == "--push" or a.startswith("--push=") or "type=registry" in a for a in args):
            block(f"'{exe}' pushing an image to a registry{where}.")

    if exe in DEPLOY:
        mode, group = DEPLOY[exe]
        sub = next((a for a in args if not a.startswith("-")), "")
        if mode == "these" and sub in group:
            block(f"'{exe} {sub}'{where} (publishes or deploys).")
        if mode == "all_but" and sub not in group:
            block(f"'{exe} {sub}'{where} (deploys).")

    if exe in ("curl", "wget", "http", "https", "xh", "xhs"):
        check_http(exe, args, where)

    if exe in ("ssh", "mosh", "sftp", "scp", "telnet"):
        if not (exe == "ssh" and args[:1] in (["-V"], ["-G"])):
            block(f"'{exe}'{where} (connection or copy to a remote server).")
    if exe == "rsync":
        targets = [a for a in args if not a.startswith("-")]
        if any(a.startswith("rsync://") or re.match(r"^[^/\s]*[^/\s\\]:", a) for a in targets):
            block(f"'rsync' to/from a remote server{where}.")

    if exe == "rclone":
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub in RCLONE_WRITE and any(re.match(r"^[A-Za-z0-9_.-]+:", a) and not re.match(r"^[A-Za-z]:[\\/]", a)
                                       for a in args if not a.startswith("-")):
            block(f"'rclone {sub}' to a remote{where}.")

    if exe in ("ansible-playbook", "ansible-pull"):
        if not any(a in ANSIBLE_SAFE for a in args):
            block(f"'{exe}'{where} (runs tasks on remote hosts; --check and --syntax-check are allowed).")
    if exe == "ansible":
        module = next((args[k + 1] for k, a in enumerate(args) if a in ("-m", "--module-name") and k + 1 < len(args)), "")
        if not any(a in ("--list-hosts", "--version", "--help", "-h") for a in args) and \
           ("-a" in args or "--args" in args or module not in ("ping", "setup", "debug")):
            block(f"'ansible'{where} with a module that can change remote hosts (only ping, setup and debug are allowed).")
    if exe == "ansible-galaxy" and any(a in ("publish", "import", "delete") for a in args):
        block(f"'ansible-galaxy' publishing or deleting{where}.")

    if exe in ("ftp", "lftp", "tftp", "ncftp", "ncftpput", "ncftpget", "pftp"):
        if not any(a in INFO for a in args):
            block(f"'{exe}'{where} (file transfer with a remote server).")

    if exe in ("nc", "ncat", "netcat"):
        if not any(a in ("--listen", "--help", "--version") or re.match(r"^-[A-Za-z]*[lzh]", a) for a in args):
            hosts = [a for a in args if not a.startswith("-") and not a.isdigit()]
            if not hosts or not LOCAL_HOSTS.match(hosts[0]):
                block(f"'{exe}' connecting to a remote host{where} (it can send any data).")
    if exe == "socat":
        for a in args:
            m = re.match(r"^(?:TCP|TCP4|TCP6|UDP|UDP4|UDP6|OPENSSL|SSL|SCTP|DCCP)[^:]*:([^:,]+)", a, re.I)
            if m and not LOCAL_HOSTS.match(m.group(1)):
                block(f"'socat' connecting to a remote host{where}.")

    if exe in ("aws", "gcloud", "az", "doctl", "gsutil", "supabase", "linode-cli"):
        if any(CLOUD_VERBS.match(a) for a in args if not a.startswith("-")):
            block(f"'{exe}' with an action that changes the cloud{where} (read-only queries only).")

def check(text, depth=0, origin=""):
    if depth > 6:
        return
    for sub in subcommands(text):
        check(sub, depth + 1, origin="$(…)")
    for seg in segments(text):
        check_tokens(tokens(seg), depth, origin)

# ---------- Changes to protected paths through Bash ----------
READ_ONLY = {"cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ls", "stat",
             "wc", "file", "diff", "cmp", "jq", "bat", "shasum", "sha256sum", "md5", "md5sum",
             "od", "xxd", "hexdump", "test", "[", "realpath", "readlink", "basename", "dirname",
             "du", "echo", "printf", "cd", "pushd", "popd", "tree", "open", "code"}
# Commands that EXECUTE what they receive: with a protected path in the same command,
# a "reader's" output could become an order (echo "rm …" | bash).
EXECUTORS = {"xargs", "parallel", "sh", "bash", "zsh", "dash", "fish", "eval", "source", ".",
             "python", "python3", "perl", "ruby", "node", "osascript", "while", "read", "find"}
CONTENT_READERS = {"cat", "jq"}
LOOP_WORDS = {"for", "done", "fi", "esac"}   # inside X=$(…), only readers that return CONTENT (not paths)
MSG = ("modifying the guard or plugin configuration from the shell. "
       "If needed, the user must do it themselves (with '!' or in their own terminal).")

def first_exe(seg):
    t = tokens(without_subcommands(seg))
    while t and (t[0] in KEYWORDS or t[0] in ASSIGNERS or os.path.basename(t[0]) in WRAPPERS
                 or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t[0])):
        if os.path.basename(t[0]) in EXECUTORS:   # xargs is both wrapper and executor
            return os.path.basename(t[0])
        t = t[1:]
        while t and t[0].startswith("-") and len(t) > 1:
            t = t[1:]
    return os.path.basename(t[0]) if t else ""

def protected_redirect(seg):
    for m in re.finditer(r"(?:\d|&)?>>?\|?\s*([^\s;|&]+)", seg):
        if is_protected(m.group(1)):
            return True
    return False

def check_protection(text, depth=0):
    if depth > 6 or not is_protected(text):
        return
    for seg in segments(text) + subcommands(text):
        if first_exe(seg) in EXECUTORS:
            block(MSG)
    for sub in subcommands(text):
        check_protection(sub, depth + 1)
    segs = segments(text)
    if any((first_exe(s) in ("cd", "pushd") or tokens(s)[:1] == ["for"]) and is_protected(s) for s in segs):
        # inside a protected folder, later commands act on it without naming it: only reads allowed
        for s in segs:
            if first_exe(s) not in READ_ONLY | LOOP_WORDS and not re.match(r"^\s*(true|false|:)?\s*$", s):
                block(MSG)
            if re.search(r"(?:^|[^<>&\d])\d?>>?\|?\s*[^\s&>]", without_subcommands(s)) \
               and not re.search(r"\d?>>?\s*/dev/null\b|>&\d", s):
                block(MSG)            # echo x > settings.json after cd into a protected folder
    for seg in segs:
        if not is_protected(seg):
            continue
        plain = without_subcommands(seg)
        if protected_redirect(plain):
            block(MSG)
        t = tokens(plain)
        while t and (t[0] in KEYWORDS or t[0] in ASSIGNERS):
            t = t[1:]
        if all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", x) for x in t):
            if is_protected(plain):
                block(MSG)        # X=<protected>; rm $X
            for sub in subcommands(seg):
                if is_protected(sub) and first_exe(sub) not in CONTENT_READERS:
                    block(MSG)    # X=$(echo <protected>); rm $X
            continue
        while t and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t[0]) and not is_protected(t[0]):
            t = t[1:]
        if not t:
            continue
        exe = os.path.basename(t[0])
        args = t[1:]
        if exe in READ_ONLY or exe in LOOP_WORDS:
            continue          # a protected 'for' list is allowed only when its body just reads (above)
        if exe == "cp":
            dest = None
            for i, a in enumerate(args):
                if a in ("-t", "--target-directory") and i + 1 < len(args):
                    dest = args[i + 1]
                elif a.startswith("--target-directory="):
                    dest = a.split("=", 1)[1]
            plain_args = [a for a in args if not a.startswith("-")]
            if dest is None and plain_args:
                dest = plain_args[-1]
            if dest is not None and not is_protected(dest) and len(plain_args) >= 2:
                continue      # copying OUT of a protected path = reading
        block(MSG)

check_protection(cmd)
check_heredoc_payloads(cmd)
check(cmd)
sys.exit(0)
