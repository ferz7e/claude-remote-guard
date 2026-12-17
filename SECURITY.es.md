# Política de seguridad

*[Read in English](SECURITY.md)*

Este plugin es una capa de seguridad, así que las formas de saltárselo importan.

**Para reportar una vulnerabilidad**, como un comando que hace push, despliega o desactiva la guardia sin ser bloqueado, usa el **reporte privado de vulnerabilidades** de GitHub en este repositorio: *Security → Report a vulnerability*. No abras un issue público para estos casos.

Incluye:
- el comando o la llamada exacta
- tu versión de Claude Code
- tu sistema operativo

**Qué cuenta como vulnerabilidad:** cualquier forma de hacer un cambio remoto sin que se bloquee (push, pull, publicar, desplegar, escritura remota), de desactivar o editar la guardia, o de borrar el registro de bloqueos.

**Qué no:** los falsos positivos (algo inofensivo se bloquea) y los límites documentados en el README (por ejemplo, un programa en un archivo que hace push por su cuenta). Los falsos positivos van en una incidencia normal, con la plantilla "False positive".

Antes de reportar, lee la sección "Límites" del [README](README.es.md).
