---
name: preguntar
description: "Responde preguntas sobre los temas ya publicados, usando solo afirmaciones verificadas y citando su fuente. Úsala cuando se pregunte algo que pueda estar en datos/temas, se pida un repaso o se quieran relacionar varios temas."
argument-hint: "[pregunta]"
---

Responde a: $ARGUMENTS

1. Busca con Grep en `datos/temas/*/verificacion.json` y `datos/temas/*/grafo.json`, con sinónimos y nombres en otras lenguas. Para preguntas que cruzan temas, sigue las entidades compartidas del grafo.
2. Responde solo con afirmaciones confirmadas o corregidas. Después de cada dato, enlaza el tema y la fuente original.
3. Si lo publicado no lo cubre, dilo en la primera frase. Ofrece buscarlo fuera, pero separa siempre lo que está verificado en el proyecto de lo que no.
4. En un tema polémico, expón las posturas del dosier sin elegir una.
