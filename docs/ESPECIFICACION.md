# Especificación

Qué hay que construir y por qué. Los valores que se pueden ajustar están en `config/`; aquí se explica cómo se usan.

## 1. Resultado esperado

| Qué | Cuándo | Dónde |
|---|---|---|
| Presentación de un tema: de 8 a 14 diapositivas, cada una con su explicación, y las de referencias | Cada día | `/temas/<id>/`, con descarga en PPTX |
| Seis preguntas del tema | Cada día | Se acumulan en el banco |
| Test de 10 preguntas (8 fáciles, 1 media y 1 difícil) | Cada domingo | `/tests/<año>-S<semana>/` |
| Portada con el tema del día, archivo, buscador y tests | En cada publicación | `/` |
| Correo con cada novedad y panel con la evolución de los resultados | Automático | Hoja privada de Google (sección 15) |

Todo es una web estática. Cualquiera con el enlace la abre, descarga las presentaciones y hace los tests sin tener cuenta en ningún sitio.

## 2. Arquitectura

El trabajo se reparte según quién lo hace mejor:

- **Los agentes** hacen lo que pide lenguaje o criterio: documentar, comprobar, ordenar una explicación, redactar preguntas.
- **El código** hace lo que debe salir siempre igual o ser demostrablemente aleatorio: sorteos, formato, validación y publicación.

Cada agente trabaja en su propio contexto y se comunica con los demás por archivos JSON. Así el verificador no hereda los errores ni las suposiciones del documentalista, y un día interrumpido se retoma desde el último archivo válido.

Todo es Python 3.12: pydantic para los formatos, Jinja2 para la web y python-pptx para los PowerPoint. El JavaScript de terceros se instala con npm con versiones fijas y se copia a `sitio/`; sin framework ni empaquetador. Las páginas no cargan nada de servidores ajenos.

## 3. Datos

```text
datos/
  catalogo.csv
  temas/2026-12-22-ejemplo-de-tema/
    tema.json            lo que salió en el sorteo
    dosier.json          afirmaciones con fuentes        (documentalista)
    verificacion.json    veredicto por afirmación        (verificador)
    grafo.json           entidades, relaciones, enlaces  (bibliotecario)
    presentacion.json    diapositivas e imágenes         (disenador)
    preguntas.json       seis preguntas                  (examinador)
    medios/              imágenes ya reducidas
  tests.jsonl            un test por línea
  correcciones.jsonl     fe de erratas
  auditorias.jsonl       veredictos de las auditorías
```

Estos archivos son la base de datos. Son texto, así que git guarda el historial y muestra las diferencias. `python -m cultura bd` los vuelca en `cultura.db` (SQLite) con las tablas `temas`, `afirmaciones`, `fuentes`, `preguntas`, `apariciones` y `relaciones` para consultarlos con SQL. Ese archivo se regenera y no se sube: un binario que cambia a diario hincharía el repositorio.

El `id` de un tema es la fecha más un resumen del título en minúsculas, sin tildes y con guiones.

## 4. Formatos

Define los modelos pydantic en `src/cultura/modelos.py` a partir de estos ejemplos, con `extra="forbid"`. Los puntos suspensivos son texto libre y `|` separa valores posibles.

**tema.json**

```json
{
  "id": "2026-12-22-ejemplo-de-tema", "numero": 1, "fecha": "2026-12-22",
  "catalogo_id": "espana-historia-001", "titulo": "…", "pregunta": "¿…?", "qid": "Q…",
  "ambito": "espana", "categoria": "historia",
  "prob_ambito": 0.35, "prob_categoria": 0.18, "semilla": 123456789, "version_pesos": "1a2b3c4d"
}
```

**dosier.json**

```json
{
  "tema_id": "…", "pregunta_guia": "¿…?", "polemico": false,
  "afirmaciones": [{
    "id": "A01", "texto": "…", "tipo": "hecho | fecha | cifra | definicion | interpretacion",
    "nucleo": true, "caduca": false,
    "cifra": {"valor": 0, "unidad": "…", "anio": 2024},
    "fuentes": [{"url": "https://…", "titulo": "…", "editor": "…", "nivel": 1,
                 "consultada": "2026-12-22", "apoyo": "resumen propio, 25 palabras como máximo"}]
  }],
  "posturas": [{"quien": "…", "que_sostiene": "…", "argumentos": ["…"], "afirmaciones": ["A12"]}],
  "dudas": ["…"], "dominios_que_faltan": ["…"]
}
```

`cifra` solo aparece en las afirmaciones de ese tipo. `posturas` es obligatorio, con dos o más, si `polemico` es verdadero.

**verificacion.json**

```json
{
  "tema_id": "…", "rehacer": false, "motivo_rehacer": null, "polemico": false,
  "afirmaciones": [{
    "id": "A01", "veredicto": "confirmada | corregida | descartada", "texto_final": "…",
    "paginas_abiertas": ["https://…"], "fuentes_nuevas": [], "motivo": null
  }],
  "neutralidad": {"veredicto": "correcta | corregir", "notas": ["…"]}
}
```

**grafo.json**

```json
{
  "tema_id": "…",
  "entidades": [{"clave": "E01", "qid": "Q…", "nombre": "…",
                 "tipo": "persona | lugar | obra | hecho | organizacion | concepto",
                 "clase": "ciudad (opcional, de la ontología)"}],
  "relaciones": [{"origen": "E01", "tipo": "sede_en", "destino": "E02", "afirmacion": "A07"}],
  "conexiones": [{"tema_id": "…", "por": "E01", "frase": "…"}]
}
```

**ontologia.json** (en `datos/`, una para todos los temas)

El vocabulario del grafo. Cada clase cuelga de otra hasta uno de los seis tipos de entidad y tiene su elemento de Wikidata. Cada relación tiene etiqueta, las clases admitidas como origen (`dominio`) y como destino (`rango`) y su propiedad de Wikidata, en el mismo sentido. La única sin propiedad es `relacionado_con`, el último recurso.

```json
{
  "clases": [{"id": "ciudad", "etiqueta": "Ciudad", "padre": "lugar", "wikidata": "Q515",
              "descripcion": "…", "alta": "base"}],
  "relaciones": [{"id": "sede_en", "etiqueta": "tiene su sede en", "dominio": ["organizacion"],
                  "rango": ["lugar"], "wikidata": "P159", "descripcion": "…", "alta": "base"}]
}
```

Crece sola: el bibliotecario añade una clase o una relación cuando el tema del día la necesita, siempre que cumpla las reglas de V18:

- tiene par en Wikidata;
- no repite el par, la etiqueta ni el id con otro género;
- cuelga de clases que ya existen;
- `alta` es el tema que la usa.

Nada se cambia ni se borra, porque otros temas lo usan. El riesgo de crecer sin revisión es la deriva: relaciones casi sinónimas con pares de Wikidata distintos. `python -m cultura ontologia` las lista con su uso, y conviene repasarla de vez en cuando.

**presentacion.json**

```json
{
  "tema_id": "…",
  "diapositivas": [
    {"tipo": "portada", "titulo": "…", "gancho": "…", "imagen": "I1", "notas": "…",
     "afirmaciones": ["A01"]},
    {"tipo": "contexto", "titulo": "…", "notas": "…", "afirmaciones": ["A01"],
     "que_es": {"texto": "…", "afirmaciones": ["A01"]},
     "donde_y_cuando": {"texto": "…", "afirmaciones": ["A02"]},
     "por_que_importa": {"texto": "…", "afirmaciones": ["A05"]}},
    {"tipo": "cronologia", "titulo": "…", "notas": "…", "afirmaciones": ["A03", "A04"],
     "hitos": [{"cuando": "…", "que": "…", "afirmaciones": ["A03"]}]}
  ],
  "imagenes": [{"clave": "I1", "archivo": "medios/i1.jpg", "alt": "…", "autor": "…",
                "licencia": "CC BY-SA 4.0", "enlace": "https://commons.wikimedia.org/…"}]
}
```

Las `afirmaciones` de la diapositiva respaldan su titular y sus notas; cada elemento lleva además las suyas.

**preguntas.json**

```json
{
  "tema_id": "…",
  "preguntas": [{
    "id": "2026-12-22-P1", "enunciado": "¿…?", "opciones": ["…", "…", "…", "…"], "correcta": 0,
    "explicacion": "…", "dificultad": "facil | media | dificil",
    "afirmaciones": ["A03"], "diapositiva": 4, "caduca": false, "retirada": false
  }]
}
```

**tests.jsonl**, una línea por test: `{"id": "2026-S52", "fecha": "2026-12-27", "semilla": 123, "preguntas": ["…"]}`.

## 5. Catálogo de temas

El catálogo es el marco muestral: solo puede salir lo que está en él. Si se le pide a un modelo «un tema al azar», repite los más típicos, así que los candidatos salen de listados externos:

- **Internacional:** la lista ampliada de unos 10.000 artículos que toda Wikipedia debería tener, en Meta-Wiki (`List of articles every Wikipedia should have/Expanded`).
- **España y celdas que queden cortas:** elementos de Wikidata relacionados con el país, ordenados por número de Wikipedias que los tratan (`sitelinks`), como medida de relevancia.

Los dos listados tienen sesgo hacia lo occidental y lo anglosajón. Los pesos fijan cuánto sale de cada ámbito, pero dentro de cada uno el sesgo sigue ahí: lo vigila el curador.

Columnas: `id, titulo, pregunta, ambito, categoria, qid, sitelinks, origen, estado, motivo`. El `estado` es `pendiente`, `publicado` o `descartado`.

Tamaño por celda para unos seis meses: `max(3, ceil(1.3 × 180 × peso_ambito × peso_categoria))`, unos 290 temas en total. Una celda sin candidatos razonables puede quedarse vacía; el sorteo lo admite.

## 6. Sorteo del tema

Ya está hecho en `seleccion.py`, con sus supuestos en la cabecera. Primero sale el ámbito, después la categoría y por último un tema al azar de esa celda. Ámbito y categoría usan una urna de masa ponderada con α = 4: el azar se conserva día a día, pero lo que ha salido poco gana probabilidad.

Con los pesos actuales, en el 95 % de las simulaciones salen de España entre 9 y 12 temas cada 30 días y entre 126 y 129 al año. Con un sorteo independiente serían entre 6 y 16, y entre 110 y 146.

`python -m cultura sortear` lee el catálogo y los `tema.json` anteriores, llama a `sortear_tema` y crea la carpeta con el nuevo `tema.json`. El catálogo marca el tema como `publicado` en el mismo commit que lo publica, no antes.

## 7. Sorteo del test

También está hecho. El peso de una pregunta es `(1 + edad/τ)^(−β) · δ^veces`, con τ = 7 días, β = 2 y δ = 0,5. Con esos valores τ es la mediana de antigüedad del test. El peso nunca llega a cero.

El test tiene 10 preguntas con cupos por dificultad (`test.cupos_dificultad`): 8 fáciles, 1 media y 1 difícil. Se sortea dentro de cada dificultad con las mismas claves, es decir, un muestreo estratificado ponderado. Si una dificultad no llega a su cupo, se completa con las más fáciles que queden. Las preguntas van de fácil a difícil: las dos últimas son la media y la difícil. En régimen, con 4 fáciles, 1 media y 1 difícil por tema, salen unas 5 de la última semana, 3 del resto del mes, 1 de los dos meses anteriores y, en uno de cada dos tests, 1 más antigua.

Quedan fuera las preguntas del mismo día, las retiradas y las que hayan salido en los dos tests anteriores. No hay más de tres del mismo tema, salvo que el banco no dé para llenar el test.

El sorteo decide qué preguntas salen y en qué orden; el de las opciones se baraja al construir la página, con la misma semilla.

## 8. Fuentes y verificación

No hay RAG para generar contenido. Las fuentes se consultan en vivo, porque un índice propio sería una copia parcial y desactualizada de ellas. La calidad depende de qué fuentes se admiten y de que alguien distinto las compruebe:

1. **Lista cerrada.** `config/fuentes.yaml` define los niveles y las reglas. Con la red limitada, el entorno cloud solo deja abrir esos dominios: la regla no depende de que un agente se acuerde de ella.
2. **Afirmaciones atómicas.** Cada dato tiene su id y sus fuentes, y se puede seguir desde la diapositiva o la pregunta hasta la página de origen.
3. **Verificación independiente.** Otro agente, con otro modelo y sin ver el razonamiento del primero, abre cada enlace y busca por su cuenta una fuente más para lo esencial.
4. **Neutralidad.** En temas discutidos se exponen las posturas con quién las sostiene y con un espacio parecido. Los hechos establecidos se dicen sin rodeos.
5. **Auditoría humana.** La skill `auditar` mide la tasa real de error con una muestra al azar.

Esto reduce los errores; no los elimina. Por eso cada presentación lleva un enlace para avisar de un fallo y la web publica las correcciones.

## 9. Presentación

### Estructura

De 8 a 14 diapositivas. La primera es `portada`, la segunda `contexto`, la tercera `idea_clave` y la última `resumen`. Después van siempre las de `referencias`, de 16 en 16, que no cuentan en el límite y las genera el código a partir de las fuentes de las afirmaciones usadas y de los créditos de las imágenes.

| Tipo | Contenido | Visual |
|---|---|---|
| `portada` | Título, gancho e imagen | sí |
| `contexto` | Para situarse: qué es, dónde y cuándo, y por qué importa | no |
| `idea_clave` | La respuesta a la pregunta guía en tres frases | no |
| `mapa` | Lugares o recorrido sobre un mapa | sí |
| `cronologia` | De 4 a 7 hitos | sí |
| `cifras` | De 2 a 4 números grandes con su contexto | sí |
| `grafico` | Barras o líneas, con unidad y fuente | sí |
| `proceso` | De 3 a 6 pasos con flechas | sí |
| `fichas` | De 2 a 4 personas, obras o lugares | sí |
| `comparativa` | Dos columnas con los mismos criterios | sí |
| `imagen_comentada` | Una imagen con hasta 4 llamadas | sí |
| `foto` | Una imagen a toda la diapositiva, con el titular y un texto breve en una franja del color de la sala | sí |
| `mito` | Lo que se cree y lo que se sabe | no |
| `posturas` | Dos o más, con la misma extensión | no |
| `conexiones` | Vínculos con temas anteriores | sí |
| `resumen` | Cinco cosas para recordar | no |

Como máximo 80 palabras visibles por diapositiva, en frases completas. Al menos el 60 % son visuales, sin contar la de contexto. Para que haya variedad: al menos 5 tipos distintos además de los fijos, ningún tipo más de dos veces, una cronología como mucho y al menos 4 diapositivas con imagen. Los límites están en `config/sistema.yaml`.

**Lenguaje llano.** Se escribe para alguien curioso que no sabe nada del tema: frases cortas y completas, sin jerga, y cada término técnico o nombre poco conocido se explica la primera vez que aparece. Las explicaciones salen de afirmaciones de tipo `definicion` del dosier, verificadas como las demás: entre 4 y 8 por tema.

**Explicación.** Todas las diapositivas salvo la portada llevan en `notas` una explicación de 30 a 120 palabras que cuenta con calma lo que la diapositiva resume. Solo usa afirmaciones confirmadas o corregidas, también para las definiciones, y sus ids van en las `afirmaciones` de la diapositiva. En la web se ve en un panel bajo la diapositiva, abierto salvo que se cierre, y en el móvil debajo de cada una; en el PPTX son las notas del orador.

### Versión web

Con reveal.js: teclado, gestos en el móvil, pantalla completa, índice, panel de explicación y versión para imprimir o guardar en PDF. Las animaciones son SVG y CSS, explican algo y se apagan con `prefers-reduced-motion`. Mapas del mundo de `world-atlas` y de España de `es-atlas`, con Canarias en su recuadro. Botones visibles: descargar PPTX, copiar enlace y avisar de un error, que abre una incidencia de GitHub con el id del tema.

### Versión PPTX

Se genera del mismo JSON con python-pptx: textos y formas editables, gráficos nativos, notas del orador y los mismos colores. Los mapas van como imagen. python-pptx no permite crear animaciones, así que solo están en la versión web.

### Aspecto

Los valores están en `config/diseno.yaml`. La idea es un museo:

- La portada llena la pantalla con el color de la sala. El número de pieza, enorme, y la imagen a sangre en una mitad.
- Las de `foto` llevan la imagen a sangre y una franja del color de la sala con el titular.
- Las demás tienen fondo blanco, titular grande arriba a la izquierda y mucho aire. El color de la sala marca un solo elemento por diapositiva: el dato, el recorrido o el hito importante.
- Abajo, la cartela: «Sala de Historia · España · Pieza 23», en pequeño, siempre en el mismo sitio.

Nada de tarjetas con sombra, degradados, iconos genéricos ni emojis.

### Imágenes

- API de Commons con un `User-Agent` que identifique el proyecto e incluya la dirección del repositorio.
- Solo anchos de miniatura estándar: pide 1280 px. Los no estándar se rechazan con un error 429.
- Lee autor y licencia de `extmetadata`. Si falta alguno, busca otra imagen.
- Guarda en JPEG, 250 KB como máximo por imagen y 1,2 MB por tema.
- Si Commons responde 429, respeta `Retry-After`. Si sigue igual, usa un mapa o un diagrama.

## 10. Preguntas y página del test

Las preguntas siguen las reglas del agente `examinador` y las de la sección 13. Cada tema aporta seis al banco: cuatro fáciles, una media y una difícil.

La página del test:

- **Entrada:** título, número de preguntas, tiempo aproximado y un botón. Si el enlace trae código, pide un alias y avisa de lo que se va a enviar (sección 15). Si no, el test se hace sin dar ningún dato.
- **Preguntas:** una por pantalla, con el color de su sala. Las opciones son botones grandes que también responden a las teclas 1 a 4. Al contestar se ve si es correcta, la explicación y un enlace a la diapositiva. El acierto y el fallo se distinguen por texto y por forma, no solo por color.
- **Resultado:** nota, aciertos por sala, repaso de los fallos con su explicación y los últimos resultados guardados en ese navegador. Dos botones: repetir y compartir.
- **Compartir:** copia un texto con la nota y un enlace que incluye el reto (`?reto=Nombre-16`). Quien lo abre ve la marca que tiene que superar. Si el enlace traía código, se conserva.

Funciona con una mano en un móvil de 360 px, con teclado y con lector de pantalla. El progreso se guarda en `localStorage` y la página sigue funcionando si no está disponible.

## 11. Web y publicación

La portada enseña el tema del día en grande, el último test y el archivo, que se filtra por sala y ámbito y se busca con MiniSearch, sin tildes ni mayúsculas. En cada tema se ven sus correcciones, si las hay.

La página `/grafo/` junta los grafos de todos los temas: una entidad con `qid` es la misma en todos los que la nombran y hace de puente entre ellos. Se ve en 3D con three.js, servido desde el propio sitio. La disposición la calcula el código con una semilla fija, en dos niveles, para que siga siendo rápida con miles de entidades. Primero van los temas, en un plano y separados al menos dos radios y un hueco. Después van las entidades de cada tema, dentro de una esfera. Así, de frente ninguna esfera tapa a otra, y al girar se ve el volumen de cada tema.

La cámara gira al arrastrar, se acerca con la rueda o pellizcando y se desplaza con el botón derecho o con dos dedos. La página también se filtra por sala y se busca sin tildes. Al elegir una entidad se ven sus relaciones, la afirmación de la que sale cada una y el enlace a su diapositiva.

Los nombres se colocan en pantalla en cada movimiento, por orden de importancia: la elegida, sus vecinas, los puentes y las más conectadas. Un nombre solo aparece si no pisa a otro ni a la esfera de otro nodo. Lo demás se ve al acercarse o al pasar por encima. Debajo está la misma información como lista, para el lector de pantalla.

El grafo también se publica como datos, en `/datos/`:

- `ontologia.ttl`: las clases (`owl:Class`) y las relaciones (`owl:ObjectProperty`, con `schema:domainIncludes` y `schema:rangeIncludes`), unidas a Wikidata con `skos:closeMatch`.
- `grafo.ttl` y `grafo.jsonld`: además, los temas, las afirmaciones publicadas (texto, diapositiva y fuentes) y las entidades. Una entidad con `qid` usa como IRI la de Wikidata, así que la misma entidad de dos temas es un solo nodo y se puede cruzar con Wikidata. Cada relación aparece como tripleta directa y como `rdf:Statement` con `prov:wasDerivedFrom` hacia la afirmación de la que sale.

GitHub Actions publica en cada push a `main` y a mano:

1. Instala, ejecuta `pytest`, `node --test google/codigo.test.mjs` y `python -m cultura validar`.
2. Construye el sitio completo con sus PPTX, `novedades.json` y la clave de cada test (sección 15).
3. Despliega con las acciones oficiales de GitHub Pages, en sus versiones actuales.

Si falla la validación no hay despliegue y la web se queda como estaba. Todas las rutas son relativas, porque el sitio cuelga de `/<repositorio>/`.

GitHub Pages admite sitios de hasta 1 GB. Con los límites de imágenes, un tema ocupa unos 2,5 MB, así que hay sitio para algo más de un año. `python -m cultura estado` avisa al llegar a 800 MB; entonces, los PPTX antiguos pasan a una versión publicada en GitHub Releases.

## 12. Preguntar sobre lo aprendido

Hasta unos 50 temas no hace falta: la skill `preguntar` busca directamente en los archivos. A partir de ahí se construye una aplicación para que cualquiera pueda preguntar sin Claude.

**Índice.** Cada afirmación verificada es un fragmento, con su tema, su diapositiva, sus entidades y sus fuentes. La unión con el grafo está en `cultura.db`: `entidades` (con `id` global, el qid si lo hay), `relaciones` (con `origen_id`, `destino_id` y `afirmacion_id`), `clases` y `tipos_relacion`. Lo mismo está en `grafo.ttl` para quien prefiera SPARQL. Para la variante 4 se detectan las entidades de la pregunta por su nombre o su qid, se toman sus relaciones a un salto y se añaden las afirmaciones que las respaldan. La ontología permite además filtrar por clase («qué organizaciones…») o por relación. Así la respuesta cita la fuente original y no una paráfrasis. Con unas 9.000 afirmaciones al año basta similitud coseno exacta en NumPy; no hace falta base de datos vectorial.

**Recuperación.** Cuatro variantes que se comparan:

1. BM25 con raíces en español y sin tildes.
2. Embeddings multilingües de un modelo pequeño que funcione en CPU.
3. Fusión de las dos por rango recíproco (RRF).
4. La tercera, más las afirmaciones vecinas en el grafo a un salto de las entidades detectadas.

**Evaluación.** El banco de preguntas ya es un conjunto etiquetado: cada una apunta a la afirmación que la responde. Mide recall@5 y MRR, con intervalos por bootstrap agrupado por tema, porque las preguntas de un tema se parecen entre sí. Dos sesgos que hay que corregir antes de sacar conclusiones:

- Las preguntas se escribieron a partir de esas mismas afirmaciones, y el vocabulario compartido favorece a BM25. Evalúa también con versiones reformuladas.
- Casi todas se resuelven con una sola afirmación, y ahí un grafo no puede lucirse. Prepara al menos 40 que exijan cruzar dos temas, y revísalas a mano.

**El grafo se gana el sitio.** Entra en la recuperación solo si mejora las preguntas que cruzan temas sin empeorar las demás. Si no, se queda para la diapositiva de conexiones y para el mapa. No se usa un GraphRAG con resúmenes de comunidades: multiplica las llamadas al modelo y responde a preguntas globales que aquí contesta mejor una consulta a la base de datos.

**Respuesta.** Solo con lo recuperado, con un enlace a la fuente tras cada dato. Si no hay apoyo suficiente dice «todavía no hemos visto ese tema». El umbral se ajusta con preguntas de temas que no están.

**Aplicación.** Streamlit, con el chat, las fuentes a un lado, un filtro por sala y el grafo navegable. Sin clave de API funciona como buscador con citas; con clave, un modelo redacta la respuesta. Se puede publicar gratis en Streamlit Community Cloud desde el mismo repositorio. La clave va en sus secretos, nunca en el código, con un límite de gasto y de preguntas por sesión.

## 13. Reglas de validación

Cada una es una función con su prueba. Los límites salen de `config/sistema.yaml`.

| Regla | Comprueba |
|---|---|
| V01 | Cada afirmación tiene las fuentes mínimas, de editores distintos, y una de nivel 1 o 2 |
| V02 | Cada URL pertenece a un dominio de `fuentes.yaml` y su nivel es el correcto; el nivel 4 no cuenta |
| V03 | Las afirmaciones de tipo `cifra` tienen valor, unidad y año |
| V04 | Todas tienen veredicto; `rehacer` es falso y la neutralidad, correcta |
| V05 | Las descartadas no pasan de `max_descartadas` |
| V06 | Número de diapositivas, orden de las fijas y palabras por diapositiva |
| V07 | Todo dato visible remite a afirmaciones confirmadas o corregidas |
| V08 | Proporción mínima de diapositivas visuales, variedad de tipos y mínimo de diapositivas con imagen |
| V09 | Las imágenes existen, pesan lo permitido y tienen autor, licencia admitida, enlace y texto alternativo |
| V10 | Un tema polémico incluye `posturas` y sus textos no difieren más de un 25 % en longitud |
| V11 | Número de preguntas, cuatro opciones distintas y referencias que existen |
| V12 | La correcta es la opción más larga como mucho en dos de las seis preguntas |
| V13 | Sin «todas las anteriores», «ninguna de las anteriores» ni preguntas casi iguales a otra del banco |
| V14 | No hay dos temas publicados con el mismo `qid` |
| V15 | `dominios_permitidos.txt` coincide con `fuentes.yaml` |
| V16 | Las entidades y relaciones del grafo apuntan a claves que existen |
| V17 | `novedades.json` y cada `clave.json` siguen el formato de la sección 15 y coinciden con lo publicado |
| V18 | La ontología cumple sus reglas de crecimiento, y cada relación y clase de los grafos existe en ella con su origen y su destino admitidos (esto último, dentro de V16) |

## 14. Particularidades del entorno cloud

- **Cada ejecución parte de cero.** Clona el repositorio y no guarda nada más. Lo que no se sube, se pierde.
- **La red está limitada** a la lista del entorno, también para WebFetch. WebSearch sí funciona sin ella, y eso engaña: el agente encuentra páginas que luego no puede abrir. Por eso `comprobar-red` va primero. Prueba cada dominio con y sin `www`; da por accesible el que conteste con cualquier código HTTP y por bloqueado el que falle al abrir el túnel o al resolver el nombre. A diario basta con una muestra que incluya Wikimedia. Con `--todos` recorre la lista entera, que se escribió a mano y puede tener algún dominio equivocado.
- **Una tarea puede aparecer como correcta sin haber hecho su trabajo.** El estado solo dice cómo terminó la sesión. El resumen final debe decir qué se publicó.
- **`gh pr` y `gh issue` no funcionan** porque usan GraphQL. Usa `gh api` con las rutas REST.
- **No uses una rama `gh-pages`.** Se publica desde Actions a partir de `main`.
- **Chrome está instalado** en `/usr/bin/google-chrome`. Sirve para las capturas; no descargues otro navegador.

## 15. Correo y resultados

Los correos y los resultados los lleva un script de Google que vive en una hoja de cálculo privada del dueño. El código está en `google/Codigo.gs` y se pega a mano; los datos se quedan en la hoja. Ni los agentes ni GitHub Actions mandan correos ni leen resultados: un agente que lee webs abiertas no debe tener acceso a un buzón.

La web y el script se entienden con cuatro formatos. Si cambia uno, cambian los dos lados y sus pruebas.

**`/novedades.json`**, con las 14 publicaciones más recientes. El script lo consulta cada hora y manda lo que no haya mandado:

```json
{
  "elementos": [
    {"id": "tema:2026-12-22-ejemplo-de-tema", "tipo": "tema", "fecha": "2026-12-22", "titulo": "…",
     "resumen": ["…", "…", "…"], "sala": "Historia", "ambito": "España", "pieza": 1, "color": "#8A2B1D",
     "url": "https://…/temas/2026-12-22-ejemplo-de-tema/", "pptx": "https://…/ejemplo-de-tema.pptx",
     "imagen": "https://…/medios/i1.jpg", "imagen_alt": "…", "imagen_credito": "Autor, licencia, origen"},
    {"id": "test:2026-S52", "tipo": "test", "fecha": "2026-12-27", "titulo": "Test de la semana 52",
     "url": "https://…/tests/2026-S52/", "n_preguntas": 20, "n_recientes": 11}
  ]
}
```

`resumen` son las tres frases de `idea_clave`. Las direcciones son absolutas y todas cuelgan de la web: la base la da `actions/configure-pages` en su salida `base_url`. `n_recientes` cuenta las preguntas con 7 días o menos.

**`/tests/<id>/clave.json`**, para corregir en el servidor. `correcta` es la posición en el orden original, antes de barajar:

```json
{
  "id": "2026-S52", "fecha": "2026-12-27",
  "preguntas": [{"id": "2026-12-22-P1", "correcta": 0, "tema_id": "2026-12-22-ejemplo-de-tema",
                 "categoria": "historia", "ambito": "espana", "dificultad": "media", "edad_dias": 5}]
}
```

**Envío**, un POST a `resultados.url_envio`. `r` es la opción elegida en el orden original, o `null` si se deja en blanco; `t`, los segundos con la página visible:

```json
{"codigo": "…", "id": "uuid del intento", "test": "2026-S52", "alias": "Ana",
 "respuestas": [{"p": "2026-12-22-P1", "r": 2, "t": 8}]}
```

**Respuesta:** `{"ok": true, "aciertos": 16, "total": 20}` o `{"ok": false, "motivo": "texto que se puede enseñar"}`. Siempre con código HTTP 200.

### En la página del test

El correo enlaza a `/tests/<id>/?c=<código>`. El código solo está en ese enlace, no en el repositorio, y evita que llegue basura de quien encuentre la web por su cuenta. Hay dos modos:

- **Con código y con `url_envio`:** pide un alias, que se recuerda en ese navegador, y avisa antes de empezar: «Al terminar, tu alias y tus respuestas se envían a quien te ha pasado este test». Al lado, la opción de hacerlo sin enviar nada.
- **En otro caso:** no pide nada ni envía nada.

Al acabar dice si el resultado ha llegado. Si falla, guarda el envío, ofrece reintentar y lo intenta otra vez en la siguiente visita. Cada intento lleva un `id` nuevo; un reintento conserva el suyo.

```js
async function enviarResultado(urlEnvio, datos) {
  // Sin cabeceras: el texto plano evita la consulta CORS previa, que Google no contesta.
  const cuerpo = JSON.stringify(datos);
  try {
    const respuesta = await fetch(urlEnvio, { method: "POST", body: cuerpo });
    return await respuesta.json();
  } catch {
    // Algún navegador móvil no deja leer la respuesta. Se repite a ciegas: el
    // script reconoce el id y no guarda dos veces el mismo intento.
    await fetch(urlEnvio, { method: "POST", body: cuerpo, mode: "no-cors" });
    return { ok: true, sinConfirmar: true };
  }
}
```

Desde el entorno cloud no se llega a Google. Prueba el envío con un servidor simulado que responda bien, mal y nada.

### Cómo leer la evolución

El porcentaje total de cada semana no sirve para saber si alguien mejora. Al principio todas las preguntas son recientes; a los tres meses, casi la mitad son de repaso y cuestan más. Con una memoria que no cambiara (85 % en lo reciente y 60 % en lo antiguo), el total bajaría del 85 % al 74 %. Por eso el panel separa «Última semana» y «Repaso», que sí se pueden comparar consigo mismos.

Además, un test de 10 preguntas da muy poca precisión: 8 aciertos equivalen a un intervalo de Wilson al 95 % entre el 49 % y el 94 %. Y como 8 son fáciles, casi todo el mundo acertará entre 7 y 9: el test sirve para repasar y disfrutar más que para medir. El panel añade la media de cuatro tests, con su intervalo. Solo cuenta el primer intento.

La hoja `respuestas` tiene una fila por respuesta, con dificultad, categoría y antigüedad en días, lista para ajustar un modelo. También sirve para revisar τ: si el acierto cae mucho a partir de cierta edad, conviene subirlo para que entren más preguntas antiguas.

### Cambios en el script

`google/codigo.test.mjs` lo prueba con los servicios de Google simulados. Después de cambiarlo hay que volver a pegarlo en la hoja y publicar una versión nueva de la misma implementación, para que la dirección no cambie: avisa siempre al dueño, porque eso no se puede hacer desde aquí.
