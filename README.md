# Cultura general diaria

Un tema de cultura general al día, contado en diez diapositivas, y un test cada domingo. Los temas salen por sorteo, con más peso para España y Europa.

## Cómo funciona

```mermaid
flowchart TB
  subgraph D["Cada día"]
    S[/"Sorteo del tema<br>(código)"/] --> A["Documentalista<br>afirmaciones con fuentes"]
    A --> B["Verificador<br>comprueba cada una"]
    B -- "si descarta demasiadas" --> A
    B --> C["Bibliotecario<br>entidades y conexiones"]
    C --> E["Diseñador<br>diapositivas"]
    E --> F["Examinador<br>seis preguntas"]
    F --> V[/"Validación<br>(código)"/]
  end
  V --> W(["Web pública<br>presentación y PPTX"])
  V --> P[("Banco de<br>preguntas")]
  P --> T[/"Sorteo del test<br>(código)"/]
  subgraph S2["Cada domingo"]
    T --> Q(["Test público"])
  end
  W --> G[/"Hoja privada de Google<br>correo y evolución"/]
  Q -- "resultados" --> G
```

Los agentes investigan, comprueban, explican y preguntan. El código sortea, da formato, valida y publica.

## De dónde sale la información

De una lista cerrada de fuentes por niveles: instituciones que producen el dato, obras de referencia y publicaciones revisadas. Cada afirmación necesita dos fuentes independientes, y un agente que no ha participado en la documentación la comprueba antes de publicarla. Wikipedia sirve para orientarse, no como fuente. La lista y las reglas están en [`config/fuentes.yaml`](config/fuentes.yaml).

Aun así puede haber errores. Cada presentación tiene un botón para avisar, y las correcciones se publican.

## Qué pasa con los resultados

Los tests se pueden hacer sin dar ningún dato. Solo si se entra con el enlace que manda por correo el autor, la página pide un alias y avisa de que las respuestas le llegarán. Se guardan en una hoja privada, no en este repositorio, y se borran a petición.

## Más detalles

- [Puesta en marcha](docs/PUESTA_EN_MARCHA.md)
- [Especificación](docs/ESPECIFICACION.md)
- [Parámetros](config/sistema.yaml)

Las imágenes conservan la licencia y la autoría que se indican en la diapositiva de referencias de cada tema.
