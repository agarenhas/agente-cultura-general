---
name: diario
description: "Publica el tema del día de principio a fin: sorteo, documentación, verificación, presentación, preguntas y web. Úsala para «el tema de hoy», en la tarea programada diaria o para terminar un día que se quedó a medias."
argument-hint: "[AAAA-MM-DD]"
---

Publica el tema de esta fecha: $ARGUMENTS. Si está vacía, usa la de hoy en Europe/Madrid.

Coordinas. No documentas, verificas ni diseñas tú: cada paso lo hace su agente en su propio contexto y deja un archivo en la carpeta del tema. Los pasos van en cadena. Los agentes suelen arrancar en segundo plano, así que espera a que cada uno termine y a que su archivo pase la validación antes de lanzar el siguiente.

A cada agente pásale solo la ruta de la carpeta y, si se repite un paso, los fallos que debe corregir. No le adelantes conclusiones: el verificador, sobre todo, debe llegar sin ellas.

1. **Prepara.** Trae la última versión de `main`. Ejecuta `python -m cultura comprobar-red`. Si falla, para y di qué dominios están bloqueados. No sigas con lo que recuerde el modelo.
2. **Sortea.** `python -m cultura sortear --fecha <fecha>` crea la carpeta con `tema.json`. Si el día ya está completo, dilo y termina. Si está a medias, sigue desde el primer archivo que falte.
3. **Documenta.** Agente `documentalista`, que escribe `dosier.json`.
4. **Verifica.** Agente `verificador`, que escribe `verificacion.json`. Si pide rehacer, devuelve los motivos al documentalista y repite los pasos 3 y 4 una vez. Si tampoco sale, marca el tema como `descartado` en el catálogo con el motivo, borra su carpeta, sortea otro y empieza de nuevo; esto, una sola vez.
5. **Conecta.** Agente `bibliotecario`, que escribe `grafo.json`.
6. **Diseña.** Agente `disenador`, que escribe `presentacion.json` y guarda las imágenes.
7. **Pregunta.** Agente `examinador`, que escribe `preguntas.json`.
8. **Valida.** `python -m cultura validar --tema <id>` y `pytest -q`. Devuelve cada error al agente responsable, dos rondas como máximo.
9. **Publica.** Commit `tema: <fecha> <título>` y push. Comprueba con `gh api` que el despliegue de GitHub Actions termina bien, que la página responde y que `novedades.json` incluye el tema. El correo sale solo a partir de ahí: no mandes nada.
10. **Resume** en tres líneas: tema y enlace, afirmaciones corregidas o descartadas, y cualquier incidencia.

Si la validación no pasa, no publiques: deja el trabajo en una rama `claude/` y abre una incidencia con `gh api` explicando qué falla. Un día sin tema es mejor que un tema con errores.
