# claude-remote-guard

*[Read in English](README.md)*

[![tests](https://github.com/ferz7e/claude-remote-guard/actions/workflows/tests.yml/badge.svg)](https://github.com/ferz7e/claude-remote-guard/actions/workflows/tests.yml)

Un plugin de Claude Code que **mantiene a los agentes lejos del código remoto**. Claude puede leer, editar, probar y hacer commits como siempre. Todo lo que cambiaría algo fuera de tu máquina se frena antes de ejecutarse, así que **tú** sigues siendo el único que hace push, pull y despliegues.

```
Claude quiere ejecutar:  git push origin main
                         🛑 BLOCKED by claude-remote-guard: 'git push'.
                            Finish your local work and ask the user to do it themselves.
```

## Por qué

Un agente de código con acceso a la terminal puede ejecutar lo mismo que tú, incluidos `git push --force`, `npm publish` o un despliegue. Casi siempre no lo hace. Pero una instrucción mal entendida, una inyección de instrucciones escondida en un archivo o una página web, o un script que decide "ejecutar nomás" pueden subir código a medio terminar, publicar un paquete o cambiar producción antes de que te des cuenta. Un push o un despliegue son difíciles de deshacer. Esta guardia los deja en tus manos.

## Qué bloquea y qué permite

| Bloquea 🛑 | Permite ✅ |
|---|---|
| `git push`, `git pull`, `send-email`, cambiar los remotos, alias de git que esconden un push | `git status`, `diff`, `log`, `show`, `blame`, `add`, `commit`, ramas, `merge`, `rebase`, `stash`, `tag`, `fetch`, `clone` |
| Escrituras con las CLI de GitHub y GitLab (`gh pr create/merge`, `glab mr merge`, releases, `gh api -X POST`…) | `gh pr view/list/diff/checks`, `glab mr view`, `gh run list`, lecturas de la API |
| Publicar: npm, pnpm, yarn, bun, cargo, twine, gem, `docker push` | Instalar paquetes, compilar, correr tests |
| Despliegues: Vercel, Netlify, Firebase, Fly, Railway, Wrangler, Terraform/OpenTofu apply, Pulumi, kubectl, Helm, Serverless, Heroku, Ansible… | `terraform plan`, `kubectl get`, `vercel dev`, `ansible-playbook --check`… |
| **Escrituras** HTTP (POST, PUT, PATCH, DELETE, subidas) a servidores remotos | Cualquier **lectura** HTTP (`curl https://…`) y escrituras a `localhost` |
| `ssh`, `scp`, `sftp`, `ftp`/`lftp`, `telnet`, `rsync` y `rclone` remotos, `nc`/`socat` a servidores remotos | `rsync`/`rclone` locales, `nc -l`, `nc -z`, `nc localhost` |
| CLIs de nube que cambian cosas (`aws`, `gcloud`, `az`, `doctl`, `gsutil`, `supabase`) | Consultas de solo lectura (`aws s3 ls`, `gcloud projects list`…) |
| Herramientas MCP que escriben en GitHub, GitLab, Bitbucket, Vercel, Netlify, npm | Herramientas MCP de solo lectura |
| Ejecutar otros agentes de código (`claude -p`, `opencode run`, `codex`, `gemini`, `aider`…), que correrían **sin** esta guardia | Su `--version` / `--help` |
| Cambiar su propia protección: los `settings.json` de Claude Code, la carpeta de plugins, la carpeta de configuración entera (`rm -rf ~/.claude`), los archivos de la guardia, `git -c core.hooksPath` | **Leerlos** y copiarlos |

**Mira por dentro** `bash -c`, `sh -c`, `eval`, `$(…)` y comillas invertidas, los scripts que ejecutas, los scripts de `npm run` (incluidos `pre`/`post`), los alias de git, los **hooks locales de git** (un hook `post-commit` que hace push bloquea `git commit`, aunque el hook se escriba en el mismo comando), los comandos escondidos en código pasado a `python -c`, `node -e` o a un heredoc de un intérprete (`os.system('…')`, `subprocess.run([…])`) y envoltorios y lanzadores como `sudo -u`, `env -S`, `timeout 5`, `nice -n`, `find -exec`, `watch`, `xargs`, `npx -y`, `npm exec`, `uvx` y `pipx run`, y shells que reciben comandos por una tubería, una redirección o `<(…)`.

**No molesta al escribir texto.** Escribir un archivo con `cat > archivo <<'EOF'` se trata como datos, así que un README que menciona `git push` no se bloquea. Esto solo vale cuando nada en el mismo comando podría ejecutar lo que se acaba de escribir.

**Falla cerrada.** Si falta `python3`, la entrada está mal formada o la guardia se rompe, la acción se **bloquea**, no se permite.

## Requisitos

- [Claude Code](https://claude.com/claude-code) en macOS o Linux (Windows: WSL)
- `python3` (3.8+) y `git`. Ninguna otra dependencia.

## Instalación

En Claude Code:
```
/plugin marketplace add ferz7e/claude-remote-guard
/plugin install remote-guard@claude-remote-guard
/reload-plugins
```
Después compruébalo:
```
/remote-guard:check test
```
Si usas varios perfiles de Claude Code (`CLAUDE_CONFIG_DIR`), instálalo en cada uno.

## Uso

No hay nada que hacer: está siempre activa mientras el plugin esté habilitado. Cuando algo se bloquea, Claude te avisa y lo ejecutas tú (escríbelo con `!` en Claude Code o usa tu terminal).

| Comando | Qué hace |
|---|---|
| `/remote-guard:check test` | Autoprueba (22 comprobaciones) |
| `/remote-guard:check log [N]` | Las últimas N acciones bloqueadas (por defecto 20) |
| `/remote-guard:check <comando>` | ¿Se bloquearía este comando? No se ejecuta nada. Ejemplo: `/remote-guard:check git push --dry-run` |

**No hay un interruptor para apagarla** desde dentro de Claude, a propósito. Para detenerla, desactiva o desinstala el plugin tú mismo:
```
/plugin disable remote-guard@claude-remote-guard
/plugin uninstall remote-guard@claude-remote-guard
```

### Registro de bloqueos

Cada bloqueo se escribe como una línea en `blocked.log`, dentro de la carpeta de datos del plugin (o en `~/.local/state/remote-guard/` si Claude Code no le da una). Guarda la hora, la carpeta, el motivo y el comando. Los tokens, contraseñas y encabezados `Authorization` del comando se tapan, el archivo es privado (`0600`) y nunca sale de tu máquina. Claude puede leerlo, pero no borrarlo. Con `REMOTE_GUARD_LOG` se puede usar otra ruta.

## Límites: lee esto

- **Es un analizador cuidadoso, no una caja de arena (sandbox).** Cubre las formas comunes y las rebuscadas de hacer push o desplegar, pero un modelo decidido podría encontrar una construcción que no entienda. Mantén la **protección de ramas** y las revisiones obligatorias en tus repos importantes como verdadera última línea de defensa.
- **El código que ejecutas puede hacer cualquier cosa.** Si un test, un paso de compilación o un Makefile de tu repo hace push o despliega, ejecutarlo lo hace. La guardia lee los scripts ejecutados directamente, los scripts de `npm run` y los hooks de git, pero no todo lo que llama un ejecutor de tests o una herramienta de compilación.
- **Los programas son opacos.** El código en línea se revisa en busca de comandos escondidos, pero un programa de Python o Node en un archivo igual puede hacer peticiones HTTP o ejecutar git de formas que la guardia nunca ve.
- **Las variables pueden esconder comandos.** Un comando o subcomando que se arma al ejecutar (`$G push`, `git $(…)`) se bloquea cuando se ve una acción remota, pero un comando totalmente indirecto no se puede leer antes de que corra.
- **Leer la configuración con un intérprete está bloqueado.** La guardia no puede saber si `python -c` solo lee un archivo protegido, así que lo bloquea. Para leer la configuración de Claude Code, usa `cat`, `grep` o `jq`.
- **La cobertura de MCP se basa en nombres.** Una herramienta MCP que escribe y tiene un nombre poco común puede pasar.
- **Solo cuida lo remoto.** No frena `rm -rf` ni `git reset --hard`. Combínala con una guardia para comandos locales destructivos, como [destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard) o [cc-safety-net](https://github.com/kenryu42/cc-safety-net). Los hooks de distintos plugins funcionan juntos.
- **La autoprotección tiene un costo.** Claude no puede editar ningún `settings.json` de Claude Code (de usuario, perfil o proyecto), porque ahí se puede apagar el plugin. Esos cambios los haces tú.

**Defensa en profundidad:** agrega también reglas de denegación en tu configuración de Claude Code (por ejemplo `"deny": ["Bash(git push:*)", "Bash(git pull:*)"]`) y activa la protección de ramas en GitHub.

## Cómo funciona

Claude Code ejecuta `hooks/guard` antes de cada llamada a Bash, Edit, Write, MultiEdit, NotebookEdit y herramientas MCP (un hook `PreToolUse`). El envoltorio ejecuta `lib/guard.py` con `python3 -I`. El código de salida `2` bloquea la llamada y Claude ve el motivo. Cualquier otro resultado inesperado también bloquea.

## Tests

```bash
bash tests/guard.sh
```
340 casos de bloqueo y permiso. Los nuevos se agregan como una línea en [`tests/cases.tsv`](tests/cases.tsv). La CI los corre en Linux y macOS, con Python 3.8 y 3.12. Si este plugin ya está habilitado en tu Claude Code, impide que un agente ejecute el archivo de tests, porque está lleno de comandos push. Ejecútalo tú con `!` o en una terminal.

## Aviso legal

Este software se ofrece **"tal cual", sin garantías de ningún tipo**, bajo la [licencia MIT](LICENSE), cuyo texto en inglés es el que tiene validez. Lo usas bajo tu propia responsabilidad. Los autores **no se hacen responsables** de daños, pérdida de datos, pushes o despliegues no deseados, costos ni otras consecuencias de su uso, incluidas las fallas o vulnerabilidades de la guardia. Es una **red de seguridad de mejor esfuerzo, no una garantía de seguridad**: mantén tus propias protecciones (protección de ramas, revisión de código, copias de seguridad, credenciales con los permisos mínimos). No está afiliado a Anthropic ni cuenta con su respaldo.

## Problemas de seguridad

Consulta [SECURITY.es.md](SECURITY.es.md). Por favor, reporta las formas de saltarse la guardia en privado.
