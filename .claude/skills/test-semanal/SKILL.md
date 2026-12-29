---
name: test-semanal
description: "Genera y publica el test de la semana con preguntas del banco y hace el mantenimiento semanal del catálogo. Úsala en la tarea programada del domingo o cuando se pida «el test de la semana»."
argument-hint: "[AAAA-MM-DD]"
---

Publica el test de esta fecha: $ARGUMENTS. Si está vacía, usa la de hoy en Europe/Madrid.

1. **Prepara.** Trae la última versión de `main` y ejecuta `python -m cultura comprobar-red`.
2. **Sortea.** `python -m cultura test --fecha <fecha>` elige las preguntas y añade una línea a `datos/tests.jsonl`. No cambies la selección porque te parezca descompensada: si hay un problema de reparto, se ajusta en `config/sistema.yaml`.
3. **Repasa.** Si alguna pregunta elegida tiene `caduca: true`, pide al agente `verificador` que compruebe si el dato sigue vigente. Si ha cambiado, corrígela con la skill `corregir`.
4. **Valida y mira.** Ejecuta la validación completa y construye la web con capturas. Haz el test entero en Chrome, en móvil y en escritorio: respuestas, explicaciones, resultado y botón de compartir. El envío de resultados pruébalo con el servidor simulado, nunca con la dirección real.
5. **Publica.** Commit `test: <semana>` y push. Comprueba el despliegue, la `clave.json` del test y que `novedades.json` lo incluye. El correo sale solo a partir de ahí.
6. **Mantén.** `python -m cultura estado`. Si un ámbito baja del mínimo de temas pendientes, lanza el agente `curador` para reponerlo y publica el catálogo nuevo.
7. **Resume:** enlace al test; cuántas preguntas son fáciles, medias y difíciles (deben ser 8, 1 y 1; si no, el banco no tenía bastantes de alguna y dilo); cuántas son de la última semana, del último mes y más antiguas; y lo que hayas repuesto o corregido.
