---
name: corregir
description: "Corrige un error en un tema o en una pregunta ya publicados y deja constancia pública. Úsala cuando alguien avise de un fallo, cuando un dato haya caducado o cuando una auditoría encuentre un error."
argument-hint: "[qué está mal y dónde]"
---

Corrige esto: $ARGUMENTS

1. Localiza la afirmación por su id y todo lo que depende de ella: diapositivas, notas, preguntas, relaciones del grafo y conexiones con otros temas.
2. Pide al agente `verificador` que compruebe la versión publicada y la propuesta, sin decirle cuál parece correcta.
3. Si había un error, corrige la afirmación y todo lo que dependa de ella. Una pregunta ya usada conserva su id; si deja de tener sentido, márcala como `retirada: true` en lugar de borrarla.
4. Añade una línea a `datos/correcciones.jsonl`: fecha, tema, id, texto anterior, texto nuevo, fuente y motivo. La web lo muestra en la página del tema.
5. Valida, publica y resume qué ha cambiado.

Si no había error, dilo y explica qué dicen las fuentes.
