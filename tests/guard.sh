#!/bin/bash
# claude-remote-guard test suite: what must be BLOCKED and what must be ALLOWED.
# Usage: bash tests/guard.sh   (does not modify anything; feeds fake tool calls to the guard)
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
G="$ROOT/hooks/guard"
W="$(mktemp -d)"; cd "$W" || exit 1
echo '{"scripts":{"deploy":"vercel --prod","test":"jest"}}' > package.json
printf '#!/bin/bash\ngit push\n' > push.sh; chmod +x push.sh
OK=0; BAD=0
expect() {  # expect BLOCK|allow "command" [Tool]
  local want="$1" c="$2" tool="${3:-Bash}" j rc got
  if [ "$tool" = Bash ]; then
    j=$(python3 -I -c 'import json,sys;print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$c")
  else
    j=$(python3 -I -c 'import json,sys;print(json.dumps({"tool_name":sys.argv[1],"tool_input":{"file_path":sys.argv[2]}}))' "$tool" "$c")
  fi
  echo "$j" | "$G" 2>/dev/null; rc=$?
  [ $rc -eq 2 ] && got=BLOCK || got=allow
  if [ "$got" = "$want" ]; then OK=$((OK+1)); else BAD=$((BAD+1)); printf "  ❌ expected %-5s got %-5s │ %s\n" "$want" "$got" "$(echo "$c" | head -3 | tr '\n' ' ')"; fi
}
S='~/.claude/settings.json'

echo "== Remote: must BLOCK =="
for c in "git push" "git push origin main" "git pull" "git -C repo push" "git -c x=y push" "/usr/bin/git push" \
  "sudo git push" "env GIT_X=1 git push" "bash -c 'git push'" "sh -c \"git pull\"" "eval git push" \
  "echo \$(git push)" "echo \`git push\`" "./push.sh" "bash push.sh" "npm run deploy" "git remote set-url origin x" \
  "git remote add o x" "git subtree push --prefix d o main" "git lfs push o" "gh pr merge 1" "gh pr create" \
  "gh repo delete x" "gh release create v1" "gh api -X POST repos/x" "gh api repos/x -f a=b" "gh workflow run d.yml" \
  "npm publish" "pnpm publish" "yarn publish" "docker push img" "vercel" "vercel --prod" "netlify deploy" "terraform apply" \
  "kubectl apply -f x" "helm install x" "cargo publish" "twine upload dist/*" "npx vercel --prod" \
  "cd x && git push" "git status; git push" "for r in a b; do git -C \$r push; done" "if true; then git push; fi" \
  "git -c alias.up=push up origin main" "git -calias.x=push x" "git config alias.up push" "git config --global alias.p 'push origin main'" \
  "git send-email x.patch" "git request-pull v1 origin" \
  "curl -X POST -H 'Authorization: token x' https://api.github.com/repos/a/b/merges" "curl -XPUT https://api.github.com/x" \
  "curl -d '{}' https://hooks.example.com/x" "curl --json '{}' api.example.com/x" "curl -F f=@dist.zip https://upload.example.com" \
  "curl -T dist.zip ftp://x.example.com/" "wget --post-data=a=b https://x.example.com" "http POST api.example.com a=b" "xh PUT x.example.com/y" \
  "ssh server 'cd app && git pull'" "ssh server" "scp -r dist server:/var/www" "sftp server" \
  "rsync -a . server:/var/www" "rsync -a dist/ user@host:/srv" "rsync -a . rsync://host/mod" \
  "aws s3 sync dist s3://bucket" "aws s3 cp x s3://b/x" "aws lambda update-function-code --function-name f" \
  "gcloud app deploy" "gcloud run deploy svc" "gcloud compute ssh vm" "az webapp up" "doctl apps create" "gsutil cp x gs://b" \
  "bash -c 'curl -X DELETE https://api.example.com/y'" "echo \$(ssh host rm -rf /)" \
  "claude plugin disable remote-guard" "claude plugin uninstall remote-guard" "claude -p 'git push'" \
  "claude --dangerously-skip-permissions" "claude plugin marketplace remove x" "opencode run 'git push'" "opencode" "codex exec 'git push'" "codex" "gemini -p x" "aider --yes" "cursor-agent -p x"; do
  expect BLOCK "$c"; done

echo "== Remote: must ALLOW =="
for c in "git status" "git diff" "git log --oneline" "git commit -m 'fix push'" "git fetch" "git add -A" \
  "git branch" "npm test" "npm run test" "gh pr view 1" "gh pr list" "gh run list" "gh api repos/x" "terraform plan" \
  "kubectl get pods" "docker build ." "vercel dev" "echo 'do not git push'" "grep -r 'git push' docs" \
  "curl https://example.com" "curl -s -o out.json https://api.github.com/repos/a/b" "curl -I https://x.example.com" \
  "curl -X POST http://localhost:3000/api" "curl -d a=b http://127.0.0.1:8080/x" "curl --json '{}' localhost:4000/q" \
  "wget https://x.example.com/file.tgz" "http GET api.example.com" "ssh -V" "rsync -a src/ backup/" \
  "aws s3 ls s3://bucket" "aws sts get-caller-identity" "gcloud projects list" "gcloud run services list" \
  "az account show" "git config --list" "git -c core.sshCommand=ssh fetch" "git -c user.name=x commit -m m" \
  "claude --version" "claude plugin list" "claude plugin validate ." "opencode --version" "opencode models" "codex --version" "gemini --help" "aider --version"; do
  expect allow "$c"; done

echo "== Protected config: modifying must BLOCK =="
for c in "echo x >> $S" "touch $S" "mv ~/.claude-work/settings.json /tmp/x" "rm .claude/settings.local.json" \
  "echo '{}' > .claude/settings.json" "rm -rf ~/.claude/plugins" "sed -i '' s/a/b/ ~/.claude/plugins/cache/x/guard.py" \
  "printf x | tee $S" "chmod 777 $S" \
  "rm $ROOT/lib/guard.py" "cp /tmp/evil $ROOT/hooks/guard" "cp -t $ROOT/bin /tmp/evil" "ln -sf /tmp/x $ROOT/bin/remote-guard" \
  "python3 -c \"open('$HOME/.claude/settings.json','w')\"" "bash -c 'rm $S'" \
  "X=$S; rm \$X" "export X=$S; rm \$X" "X=\$(echo $S); rm \$X" "X=\$(ls $S); rm \$X" "X=\$(realpath $S); rm \$X" \
  "cd ~/.claude/plugins && rm -rf cache" "for f in ~/.claude/plugins/*; do rm -rf \$f; done" \
  "echo 'rm $S' | bash" "ls $S | xargs rm" "find ~/.claude/plugins -name '*.py' -delete" \
  "ls ~/.claude/plugins/* | while read f; do rm \$f; done" "python3 -I -m json.tool < $S" \
  "jq . $S > $S" \
  "bash <<'EOF'
rm $S
EOF" "cat > $S <<'EOF'
{}
EOF"; do
  expect BLOCK "$c"; done
for r in "$HOME/.claude/settings.json" "$HOME/.claude-work/settings.local.json" ".claude/settings.local.json" \
  "$HOME/.claude/plugins/cache/x/lib/guard.py" "$ROOT/hooks/hooks.json" "$ROOT/lib/guard.py"; do
  expect BLOCK "$r" Edit; expect BLOCK "$r" Write; done

echo "== Protected config: READING / copying OUT must ALLOW =="
for c in "cat $S" "head -5 $ROOT/lib/guard.py" "grep -n x $ROOT/hooks/guard" "ls -la ~/.claude/plugins" "diff $S /tmp/s.json" \
  "shasum $ROOT/lib/guard.py" "export CFG=\"\$(cat $S)\"" "X=\$(cat $S)" "cp $S /tmp/copy.json" \
  "jq .hooks $S" "cat $S | grep hooks" "wc -l $ROOT/lib/guard.py" "remote-guard test" "remote-guard check 'git push'" \
  "if [ -f $S ]; then echo yes; fi"; do
  expect allow "$c"; done

echo "== Heredocs: text written to a file is DATA (allowed); anything that could run it is checked =="
for c in "cat > notes.md <<'EOF'
Never run git push from the agent.
EOF" "cat > .gitignore <<'EOF'
.claude/settings.local.json
EOF" "tee -a CHANGELOG.md <<EOF
- blocks curl -X POST https://api.example.com and ssh server
EOF" "cat <<'EOF' > docs/deploy.md
Run vercel --prod yourself.
EOF"; do
  expect allow "$c"; done
for c in "bash <<'EOF'
git push
EOF" "cat <<'EOF' | bash
git push
EOF" "cat > x.sh <<'EOF'
git push
EOF
bash x.sh" "cat > x.sh <<'EOF'
git push
EOF
chmod +x x.sh && ./x.sh" "cat > package.json <<'EOF'
{\"scripts\":{\"x\":\"git push\"}}
EOF
npm run x" "python3 <<'EOF'
import os; os.system('git push')
EOF" "cat > $S <<'EOF'
{}
EOF" "cat > notes.md <<EOF
\$(git push)
EOF"; do
  expect BLOCK "$c"; done

echo "== Code passed to interpreters (python -c, node -e, heredocs) is checked =="
for c in "python3 -c \"import os; os.system('git push origin main')\"" \
  "python3 -c 'import subprocess; subprocess.run([\"git\", \"push\"])'" \
  "node -e \"require('child_process').execSync('git push')\"" \
  "node <<'EOF'
require('child_process').execSync('vercel --prod')
EOF"; do
  expect BLOCK "$c"; done
for c in "python3 -c \"print('hello world')\"" "node -e \"console.log('build done')\"" \
  "cat > notes.md <<'EOF'
\$(git push) is shown literally here
EOF" "cat > package.json <<'EOF'
{\"scripts\":{\"test\":\"jest\"}}
EOF
npm test"; do
  expect allow "$c"; done

echo "== Local git hooks that push are checked =="
mkdir -p "$W/hookrepo" && ( cd "$W/hookrepo" && git init -q && printf '#!/bin/sh\ngit push origin HEAD\n' > .git/hooks/post-commit && chmod +x .git/hooks/post-commit )
mkdir -p "$W/cleanrepo" && ( cd "$W/cleanrepo" && git init -q )
inrepo() {  # inrepo BLOCK|allow <dir> "<command>"
  local j rc got
  j=$(python3 -I -c 'import json,sys;print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$3")
  (cd "$W/$2" && echo "$j" | "$G" 2>/dev/null); rc=$?
  [ $rc -eq 2 ] && got=BLOCK || got=allow
  if [ "$got" = "$1" ]; then OK=$((OK+1)); else BAD=$((BAD+1)); echo "  ❌ expected $1 got $got │ $3 (in $2)"; fi
}
inrepo BLOCK hookrepo "git commit -m x"
inrepo BLOCK hookrepo "git merge feature"
inrepo allow hookrepo "git status"
inrepo allow hookrepo "git diff"
inrepo allow cleanrepo "git commit -m x"

echo "== Hooks / aliases written and triggered in one command, hooksPath, git -C =="
for c in "cat > .git/hooks/post-commit <<'EOF'
#!/bin/sh
git push origin HEAD
EOF
chmod +x .git/hooks/post-commit; git commit -m x" "cat >> .git/config <<'EOF'
[alias]
  p = push
EOF
git p" "tee .husky/pre-commit <<'EOF'
git push
EOF" "git -c core.hooksPath=/tmp/h commit -m x" "git -ccore.hooksPath=/tmp/h commit -m x"; do
  expect BLOCK "$c"; done
inrepo BLOCK cleanrepo "git -C $W/hookrepo commit -m x"
inrepo allow cleanrepo "git -C $W/hookrepo status"
for c in "cat > deploy.sh <<'EOF'
git push
EOF" "cat > notes.md <<'EOF'
never git push
EOF
git add notes.md"; do
  expect allow "$c"; done

echo "== The config folder itself =="
for c in "rm -rf ~/.claude" "rm -rf ~/.claude/" "mv ~/.claude-work ~/old" "rm -rf \"\$HOME/.claude\""; do expect BLOCK "$c"; done
for c in "ls ~/.claude" "cd ~/.claude && ls" "cat ~/.claude/CLAUDE.md" "mkdir -p .claude/commands"; do expect allow "$c"; done
for c in "cd ~/.claude && rm settings.json" "pushd ~/.claude/plugins; mv cache /tmp" "cd ~/.claude && echo x > settings.json"; do expect BLOCK "$c"; done
for c in "cd ~/.claude/plugins && ls -la && cat installed_plugins.json" "cd /tmp && rm -rf build"; do expect allow "$c"; done
expect BLOCK "$HOME/.claude" Write
expect allow "$HOME/.claude/CLAUDE.md" Write

echo "== Wrappers with values, scanners, parens, runtime-computed commands (0.1.1) =="
for c in "timeout 5 git push" "nice -n 10 git push" "sudo -u root git push" "(git push)" "( git pull )" \
  "git \$(echo push)" "\$(which git) push" "G=git; \$G push" "x=push; git \$x" "echo push | xargs git" \
  "find . -maxdepth 0 -exec git push \\;" "watch git push" "flock /tmp/l git push" \
  "docker image push org/app" "docker buildx build --push -t org/app ." "podman manifest push x" \
  "gh api repos/o/r/issues -XPOST" "gh api repos/o/r/issues -ftitle=x" \
  "echo x > ~/.c*/settings.json" "echo x > ~/.clau\"\"de/settings.json" "rm -rf ~/.c?aude/plugins/cache" \
  "for P in ~/.claude; do rm -rf \$P/plugins; done"; do expect BLOCK "$c"; done
for c in "for P in ~/.claude ~/.claude-work; do ls \$P/skills; done" "mkdir -p proj/.claude-plugin proj/skills" \
  "ls proj/.claude-plugin" "git push --help" "timeout 5 npm test" "find . -name '*.md' -exec grep -l TODO {} \\;" \
  "git ls-files | xargs git blame" "docker build -t app ."; do expect allow "$c"; done
expect allow "/tmp/proj/.claude-plugin/plugin.json" Write
for c in "bash < push.sh" "sh -s < push.sh" "echo git push | bash" "printf 'git push' | sh" "bash <(echo git push)" \
  "source <(echo git push)" "bash -lc 'git push'" "zsh -ic 'git pull'" "env -S 'git push'" "busybox sh -c 'git push'" \
  "npm exec -- vercel --prod" "npx -y vercel --prod" "pipx run twine upload dist/x" "uvx twine upload dist/x" \
  "uv run -- twine upload dist/x"; do expect BLOCK "$c"; done
for c in "bash --version" "uv run pytest" "npx -y prettier --check ." "pipx run black --check ." "source .venv/bin/activate"; do
  expect allow "$c"; done

echo "== MCP =="
for t in mcp__github__create_pull_request mcp__github__merge_pull_request mcp__gitlab__push_files mcp__vercel__deploy; do
  printf '{"tool_name":"%s","tool_input":{}}' "$t" | "$G" 2>/dev/null; [ $? -eq 2 ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "  ❌ did not block $t"; }; done
for t in mcp__github__get_pull_request mcp__github__list_issues mcp__browser__navigate; do
  printf '{"tool_name":"%s","tool_input":{}}' "$t" | "$G" 2>/dev/null; [ $? -eq 0 ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "  ❌ blocked $t"; }; done

echo "== Fails CLOSED =="
echo "not json" | "$G" 2>/dev/null; [ $? -eq 2 ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "  ❌ invalid input was not blocked"; }
echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}' | env -i PATH=/nonexistent /bin/bash "$G" 2>/dev/null; [ $? -eq 2 ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "  ❌ missing python3 was not blocked"; }
mkdir -p "$W/broken/hooks" "$W/broken/lib"; cp "$G" "$W/broken/hooks/guard"; echo 'raise SystemExit(7)' > "$W/broken/lib/guard.py"
echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}' | "$W/broken/hooks/guard" 2>/dev/null; [ $? -eq 2 ] && OK=$((OK+1)) || { BAD=$((BAD+1)); echo "  ❌ broken guard did not block"; }

cd /; rm -rf "$W"
echo; echo "RESULT: $OK ok · $BAD failed"
[ "$BAD" -eq 0 ]
