"""Reglas de validación (sección 13 de la especificación).

Cada regla V01…V17 es una función pura que devuelve la lista de fallos que
encuentra, en texto que se puede enseñar. `validar_tema` y `validar_todo` las
aplican en orden y son las únicas que leen archivos.
"""

from __future__ import annotations

import difflib
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from cultura.config import Config, ConfigPresentacion, Fuentes
from cultura.datos import (
    ESTADOS_CATALOGO,
    PASOS,
    TemaCargado,
    cargar_temas,
    describir_error_validacion,
    leer_catalogo,
    leer_correcciones,
    leer_ontologia,
    leer_tests,
    normalizar,
    quitar_tildes,
)
from cultura.modelos import (
    TIPOS_ENTIDAD,
    TIPOS_VISUALES,
    Afirmacion,
    Clave,
    Conexiones,
    Diapositiva,
    Dosier,
    Fuente,
    Grafo,
    Novedades,
    NovedadTema,
    Ontologia,
    Posturas,
    Pregunta,
    Preguntas,
    Presentacion,
    Tema,
    TestPublicado,
    Verificacion,
    contar_palabras,
)

# Límites de imágenes de la sección 9.
MAX_BYTES_IMAGEN = 250 * 1024
MAX_BYTES_IMAGENES_TEMA = int(1.2 * 1024 * 1024)
PATRON_LICENCIA = re.compile(
    r"^(Dominio público|CC0( 1\.0)?|CC BY( [1-4]\.0)?|CC BY-SA( [1-4]\.0)?)$"
)
RELACION_GENERICA = "relacionado_con"
TIPOS_FIJOS = ("portada", "contexto", "idea_clave", "resumen")
ORDEN_INICIAL = ["portada", "contexto", "idea_clave"]
DIFERENCIA_MAXIMA_POSTURAS = 0.25
SIMILITUD_MAXIMA_PREGUNTAS = 0.9
COMODINES = ("todas las anteriores", "ninguna de las anteriores")


@dataclass(frozen=True)
class Fallo:
    regla: str
    donde: str
    mensaje: str

    def __str__(self) -> str:
        return f"[{self.regla}] {self.donde}: {self.mensaje}"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def dominio_de(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def nivel_de_url(url: str, nivel_de_dominio: Mapping[str, int]) -> int | None:
    """Nivel del dominio más específico de la lista que contiene la URL."""
    host = dominio_de(url)
    candidatos = [d for d in nivel_de_dominio if host == d or host.endswith(f".{d}")]
    if not candidatos:
        return None
    return nivel_de_dominio[max(candidatos, key=len)]


def lineas_dominios_permitidos(fuentes: Fuentes) -> list[str]:
    """Contenido esperado de config/dominios_permitidos.txt."""
    dominios = [d for nivel in fuentes.niveles.values() for d in nivel.dominios]
    return [linea for d in dominios for linea in (d, f"*.{d}")]


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------


def v01_fuentes_minimas(
    afirmaciones: Sequence[Afirmacion],
    fuentes_minimas: int,
    fuentes_extra: Mapping[str, Sequence[Fuente]] | None = None,
) -> list[str]:
    """Fuentes mínimas de editores distintos, una de nivel 1 o 2; el nivel 4 no cuenta."""
    fallos = []
    for afirmacion in afirmaciones:
        fuentes = [*afirmacion.fuentes, *(fuentes_extra or {}).get(afirmacion.id, [])]
        validas = [f for f in fuentes if f.nivel <= 3]
        editores = {normalizar(f.editor) for f in validas}
        if len(editores) < fuentes_minimas:
            fallos.append(
                f"{afirmacion.id}: {len(editores)} editores distintos de nivel 1 a 3; "
                f"hacen falta {fuentes_minimas}"
            )
        if not any(f.nivel <= 2 for f in validas):
            fallos.append(f"{afirmacion.id}: ninguna fuente es de nivel 1 o 2")
    return fallos


def v02_dominios(
    fuentes: Iterable[tuple[str, Fuente]], nivel_de_dominio: Mapping[str, int]
) -> list[str]:
    """Cada URL es de un dominio de fuentes.yaml y declara el nivel que le toca."""
    fallos = []
    for donde, fuente in fuentes:
        nivel = nivel_de_url(fuente.url, nivel_de_dominio)
        if nivel is None:
            fallos.append(f"{donde}: {dominio_de(fuente.url)} no está en fuentes.yaml")
        elif nivel != fuente.nivel:
            fallos.append(
                f"{donde}: {dominio_de(fuente.url)} es de nivel {nivel}, no {fuente.nivel}"
            )
    return fallos


def v03_cifras(afirmaciones: Sequence[Afirmacion]) -> list[str]:
    """Las afirmaciones de tipo cifra llevan valor, unidad y año."""
    fallos = []
    for afirmacion in afirmaciones:
        if afirmacion.tipo != "cifra":
            continue
        cifra = afirmacion.cifra
        faltan = [
            nombre
            for nombre, valor in (
                ("valor", cifra.valor if cifra else None),
                ("unidad", cifra.unidad if cifra else None),
                ("año", cifra.anio if cifra else None),
            )
            if valor is None or valor == ""
        ]
        if faltan:
            fallos.append(f"{afirmacion.id}: a la cifra le falta {', '.join(faltan)}")
    return fallos


def v04_veredictos(dosier: Dosier, verificacion: Verificacion) -> list[str]:
    """Todas tienen veredicto, no hay que rehacer y la neutralidad es correcta."""
    fallos = []
    del_dosier = [a.id for a in dosier.afirmaciones]
    verificadas = [a.id for a in verificacion.afirmaciones]
    if len(verificadas) != len(set(verificadas)):
        fallos.append("hay afirmaciones con más de un veredicto")
    if sin := sorted(set(del_dosier) - set(verificadas)):
        fallos.append(f"sin veredicto: {', '.join(sin)}")
    if sobran := sorted(set(verificadas) - set(del_dosier)):
        fallos.append(f"veredictos de afirmaciones que no están en el dosier: {', '.join(sobran)}")
    for afirmacion in verificacion.afirmaciones:
        if afirmacion.veredicto != "descartada" and not afirmacion.texto_final.strip():
            fallos.append(f"{afirmacion.id}: falta texto_final")
        if afirmacion.veredicto != "confirmada" and not (afirmacion.motivo or "").strip():
            fallos.append(f"{afirmacion.id}: una afirmación {afirmacion.veredicto} lleva motivo")
        if not afirmacion.paginas_abiertas:
            fallos.append(f"{afirmacion.id}: no consta ninguna página abierta")
    if verificacion.rehacer:
        fallos.append(f"el verificador pide rehacer: {verificacion.motivo_rehacer or 'sin motivo'}")
    if verificacion.neutralidad.veredicto != "correcta":
        fallos.append("la neutralidad no es correcta")
    return fallos


def v05_descartadas(verificacion: Verificacion, max_descartadas: float) -> list[str]:
    total = len(verificacion.afirmaciones)
    descartadas = sum(a.veredicto == "descartada" for a in verificacion.afirmaciones)
    if total and descartadas / total > max_descartadas:
        return [f"{descartadas} de {total} descartadas; el máximo es {max_descartadas:.0%}"]
    return []


def palabras_visibles(presentacion: Presentacion, grafo: Grafo | None) -> list[int]:
    recuentos = []
    for diapositiva in presentacion.diapositivas:
        textos = diapositiva.textos_visibles()
        if isinstance(diapositiva, Conexiones) and grafo is not None:
            textos += [c.frase for c in grafo.conexiones]
        recuentos.append(sum(contar_palabras(t) for t in textos))
    return recuentos


def v06_estructura(
    presentacion: Presentacion, limites: ConfigPresentacion, grafo: Grafo | None = None
) -> list[str]:
    """Número de diapositivas, orden de las fijas, palabras por diapositiva y notas."""
    fallos = []
    tipos: list[str] = [d.tipo for d in presentacion.diapositivas]
    if not limites.min_diapositivas <= len(tipos) <= limites.max_diapositivas:
        fallos.append(
            f"{len(tipos)} diapositivas; deben ser de {limites.min_diapositivas} "
            f"a {limites.max_diapositivas} sin contar las referencias"
        )
    if tipos[: len(ORDEN_INICIAL)] != ORDEN_INICIAL or tipos[-1] != "resumen":
        fallos.append(
            "deben empezar por portada, contexto e idea_clave, en ese orden, y acabar en resumen"
        )
    for fijo in TIPOS_FIJOS:
        if tipos.count(fijo) > 1:
            fallos.append(f"solo puede haber una diapositiva {fijo}")
    for numero, palabras in enumerate(palabras_visibles(presentacion, grafo), start=1):
        if palabras > limites.max_palabras:
            fallos.append(
                f"diapositiva {numero}: {palabras} palabras visibles; máximo {limites.max_palabras}"
            )
    for numero, diapositiva in enumerate(presentacion.diapositivas, start=1):
        if diapositiva.tipo == "portada":
            continue
        en_notas = contar_palabras(diapositiva.notas)
        if not limites.min_palabras_notas <= en_notas <= limites.max_palabras_notas:
            fallos.append(
                f"diapositiva {numero}: la explicación (notas) tiene {en_notas} palabras; "
                f"deben ser de {limites.min_palabras_notas} a {limites.max_palabras_notas}"
            )
    return fallos


def v07_respaldo(presentacion: Presentacion, verificacion: Verificacion) -> list[str]:
    """Todo dato visible remite a afirmaciones confirmadas o corregidas."""
    fallos = []
    validas = verificacion.validas()
    for numero, diapositiva in enumerate(presentacion.diapositivas, start=1):
        donde = f"diapositiva {numero} ({diapositiva.tipo})"
        if not diapositiva.afirmaciones and not isinstance(diapositiva, Conexiones):
            fallos.append(f"{donde}: el titular no remite a ninguna afirmación")
        for posicion, elemento in enumerate(diapositiva.elementos(), start=1):
            if not elemento.afirmaciones:
                fallos.append(f"{donde}, elemento {posicion}: no remite a ninguna afirmación")
        referidas = [
            *diapositiva.afirmaciones,
            *(i for e in diapositiva.elementos() for i in e.afirmaciones),
        ]
        for identificador in referidas:
            if identificador not in validas:
                fallos.append(f"{donde}: {identificador} no está confirmada ni corregida")
    return fallos


def v08_visuales(presentacion: Presentacion, limites: ConfigPresentacion) -> list[str]:
    """Proporción de visuales, variedad de tipos y diapositivas con imagen.

    La de contexto, obligatoria y de texto, no cuenta en la proporción.
    """
    fallos = []
    contadas = [d for d in presentacion.diapositivas if d.tipo != "contexto"]
    total = len(contadas)
    visuales = sum(d.tipo in TIPOS_VISUALES for d in contadas)
    minimo = limites.min_proporcion_visual
    if total and visuales / total < minimo:
        fallos.append(f"{visuales} de {total} diapositivas son visuales; el mínimo es {minimo:.0%}")
    variables = Counter(d.tipo for d in presentacion.diapositivas if d.tipo not in TIPOS_FIJOS)
    if len(variables) < limites.min_tipos_distintos:
        fallos.append(
            f"solo hay {len(variables)} tipos de diapositiva además de los fijos; "
            f"deben ser al menos {limites.min_tipos_distintos}"
        )
    for tipo, veces in sorted(variables.items()):
        if veces > limites.max_repeticiones:
            fallos.append(f"{veces} diapositivas {tipo}; como mucho {limites.max_repeticiones}")
    if variables["cronologia"] > limites.max_cronologias:
        fallos.append(
            f"{variables['cronologia']} cronologías; como mucho {limites.max_cronologias}"
        )
    con_imagen = sum(diapositiva_con_imagen(d) for d in presentacion.diapositivas)
    if con_imagen < limites.min_diapositivas_con_imagen:
        fallos.append(
            f"{con_imagen} diapositivas con imagen; deben ser al menos "
            f"{limites.min_diapositivas_con_imagen}"
        )
    return fallos


def diapositiva_con_imagen(diapositiva: Diapositiva) -> bool:
    """Portada, foto e imagen comentada siempre la llevan; las fichas, si alguna tiene."""
    return bool(diapositiva.claves_imagen())


def v09_imagenes(presentacion: Presentacion, carpeta_tema: Path) -> list[str]:
    """Las imágenes existen, pesan lo permitido y tienen autor, licencia, enlace y alt."""
    fallos = []
    claves = [i.clave for i in presentacion.imagenes]
    if len(claves) != len(set(claves)):
        fallos.append("hay claves de imagen repetidas")
    for numero, diapositiva in enumerate(presentacion.diapositivas, start=1):
        for clave in diapositiva.claves_imagen():
            if clave not in claves:
                fallos.append(f"diapositiva {numero}: la imagen {clave} no está en `imagenes`")
    total = 0
    for imagen in presentacion.imagenes:
        ruta = carpeta_tema / imagen.archivo
        if not ruta.is_file():
            fallos.append(f"{imagen.clave}: no existe {imagen.archivo}")
        else:
            peso = ruta.stat().st_size
            total += peso
            if peso > MAX_BYTES_IMAGEN:
                fallos.append(f"{imagen.clave}: pesa {peso // 1024} KB; máximo 250 KB")
            if ruta.read_bytes()[:3] != b"\xff\xd8\xff":
                fallos.append(f"{imagen.clave}: no es un JPEG")
        if not imagen.autor.strip():
            fallos.append(f"{imagen.clave}: falta el autor")
        if not PATRON_LICENCIA.match(imagen.licencia):
            fallos.append(f"{imagen.clave}: licencia no admitida «{imagen.licencia}»")
        if not imagen.enlace.startswith("https://"):
            fallos.append(f"{imagen.clave}: falta el enlace al origen")
        if not imagen.alt.strip():
            fallos.append(f"{imagen.clave}: falta el texto alternativo")
    if total > MAX_BYTES_IMAGENES_TEMA:
        fallos.append(f"las imágenes suman {total // 1024} KB; máximo 1,2 MB por tema")
    return fallos


def _diferencia_relativa(longitudes: Sequence[int]) -> float:
    """Cuánto más larga es la más larga que la más corta, en proporción."""
    return max(longitudes) / max(min(longitudes), 1) - 1


def v10_posturas(
    dosier: Dosier, verificacion: Verificacion | None, presentacion: Presentacion | None
) -> list[str]:
    """Un tema polémico expone dos o más posturas de extensión parecida."""
    polemico = dosier.polemico or (verificacion is not None and verificacion.polemico)
    if not polemico:
        return []
    fallos = []
    if len(dosier.posturas) < 2:
        fallos.append("tema polémico: el dosier necesita dos o más posturas")
    else:
        longitudes = [
            len(p.que_sostiene) + sum(len(a) for a in p.argumentos) for p in dosier.posturas
        ]
        if _diferencia_relativa(longitudes) > DIFERENCIA_MAXIMA_POSTURAS:
            fallos.append(f"las posturas del dosier difieren en longitud: {longitudes} caracteres")
    if presentacion is not None:
        diapositivas = [d for d in presentacion.diapositivas if isinstance(d, Posturas)]
        if not diapositivas:
            fallos.append("tema polémico: falta la diapositiva de posturas")
        for diapositiva in diapositivas:
            longitudes = [len(e.texto) for e in diapositiva.posturas]
            if _diferencia_relativa(longitudes) > DIFERENCIA_MAXIMA_POSTURAS:
                fallos.append(
                    f"las posturas de la diapositiva difieren en longitud: {longitudes} caracteres"
                )
    return fallos


def v11_preguntas(
    preguntas: Preguntas,
    tema: Tema,
    verificacion: Verificacion,
    presentacion: Presentacion,
    por_tema: int,
    opciones: int,
) -> list[str]:
    """Número de preguntas, cuatro opciones distintas y referencias que existen."""
    fallos = []
    if len(preguntas.preguntas) != por_tema:
        fallos.append(f"{len(preguntas.preguntas)} preguntas; deben ser {por_tema}")
    ids = [p.id for p in preguntas.preguntas]
    if len(ids) != len(set(ids)):
        fallos.append("hay ids de pregunta repetidos")
    validas = verificacion.validas()
    n_diapositivas = len(presentacion.diapositivas)
    for pregunta in preguntas.preguntas:
        if not pregunta.id.startswith(f"{tema.fecha.isoformat()}-P"):
            fallos.append(f"{pregunta.id}: el id debe empezar por {tema.fecha.isoformat()}-P")
        if len(pregunta.opciones) != opciones:
            fallos.append(f"{pregunta.id}: {len(pregunta.opciones)} opciones; deben ser {opciones}")
        if len({normalizar(o) for o in pregunta.opciones}) != len(pregunta.opciones):
            fallos.append(f"{pregunta.id}: hay opciones repetidas")
        if any(not o.strip() for o in pregunta.opciones):
            fallos.append(f"{pregunta.id}: hay opciones vacías")
        if not 0 <= pregunta.correcta < len(pregunta.opciones):
            fallos.append(f"{pregunta.id}: la correcta no es una de las opciones")
        for identificador in pregunta.afirmaciones:
            if identificador not in validas:
                fallos.append(f"{pregunta.id}: {identificador} no está confirmada ni corregida")
        if pregunta.diapositiva > n_diapositivas:
            fallos.append(f"{pregunta.id}: la diapositiva {pregunta.diapositiva} no existe")
    return fallos


def v12_correcta_larga(preguntas: Sequence[Pregunta], maximo: int = 2) -> list[str]:
    """La correcta es la opción más larga como mucho en dos preguntas."""
    delatoras = [
        p.id
        for p in preguntas
        if 0 <= p.correcta < len(p.opciones)
        and all(
            len(p.opciones[p.correcta]) > len(o)
            for i, o in enumerate(p.opciones)
            if i != p.correcta
        )
    ]
    if len(delatoras) > maximo:
        return [
            (
                f"la correcta es la opción más larga en {len(delatoras)} preguntas "
                f"({', '.join(delatoras)}); máximo {maximo}"
            )
        ]
    return []


def v13_comodines_y_repetidas(
    preguntas: Sequence[Pregunta], resto_del_banco: Sequence[Pregunta]
) -> list[str]:
    """Sin «todas/ninguna de las anteriores» ni preguntas casi iguales a otra del banco."""
    fallos = []
    for pregunta in preguntas:
        textos = [pregunta.enunciado, *pregunta.opciones]
        if any(comodin in normalizar(t) for t in textos for comodin in COMODINES):
            fallos.append(f"{pregunta.id}: usa «todas» o «ninguna de las anteriores»")
    comparadas = [*preguntas, *resto_del_banco]
    for posicion, pregunta in enumerate(preguntas):
        propio = normalizar(pregunta.enunciado)
        for otra in comparadas[posicion + 1 :]:
            similitud = difflib.SequenceMatcher(None, propio, normalizar(otra.enunciado)).ratio()
            if similitud >= SIMILITUD_MAXIMA_PREGUNTAS:
                fallos.append(f"{pregunta.id}: casi igual que {otra.id} ({similitud:.0%})")
    return fallos


def v14_qid_unicos(temas: Sequence[Tema]) -> list[str]:
    vistos: dict[str, str] = {}
    fallos = []
    for tema in temas:
        if tema.qid in vistos:
            fallos.append(f"{tema.id} y {vistos[tema.qid]} comparten el qid {tema.qid}")
        vistos.setdefault(tema.qid, tema.id)
    return fallos


def v15_dominios_permitidos(texto: str, fuentes: Fuentes) -> list[str]:
    if texto.split() != lineas_dominios_permitidos(fuentes):
        return [
            "dominios_permitidos.txt no coincide con fuentes.yaml: ejecuta `python -m cultura dominios`"
        ]
    return []


def v16_grafo(
    grafo: Grafo,
    verificacion: Verificacion,
    temas_anteriores: Sequence[str],
    ontologia: Ontologia,
) -> list[str]:
    """Entidades, relaciones y conexiones apuntan a claves que existen y siguen la ontología."""
    fallos = []
    claves = [e.clave for e in grafo.entidades]
    if len(claves) != len(set(claves)):
        fallos.append("hay claves de entidad repetidas")
    entidades = {e.clave: e for e in grafo.entidades}
    for entidad in grafo.entidades:
        if entidad.clase is None:
            continue
        if ontologia.clase(entidad.clase) is None:
            fallos.append(f"{entidad.clave}: la clase {entidad.clase} no está en la ontología")
        elif entidad.tipo not in ontologia.ascendientes(entidad.clase):
            fallos.append(f"{entidad.clave}: la clase {entidad.clase} no es un tipo de {entidad.tipo}")
    validas = verificacion.validas()
    for relacion in grafo.relaciones:
        for extremo in (relacion.origen, relacion.destino):
            if extremo not in claves:
                fallos.append(f"relación {relacion.tipo}: la entidad {extremo} no existe")
        if relacion.afirmacion not in validas:
            fallos.append(
                f"relación {relacion.tipo}: {relacion.afirmacion} no está confirmada ni corregida"
            )
        definida = ontologia.relacion(relacion.tipo)
        if definida is None:
            fallos.append(f"relación {relacion.tipo}: no está en la ontología")
            continue
        for extremo, admitidas, papel in (
            (relacion.origen, definida.dominio, "origen"),
            (relacion.destino, definida.rango, "destino"),
        ):
            extremo_entidad = entidades.get(extremo)
            if extremo_entidad and not set(ontologia.ascendientes(extremo_entidad.clase_efectiva)) & set(admitidas):
                fallos.append(
                    f"relación {relacion.tipo} {relacion.origen}→{relacion.destino}: el {papel} es "
                    f"{extremo_entidad.clase_efectiva} y debe ser {' o '.join(admitidas)}"
                )
    for conexion in grafo.conexiones:
        if conexion.tema_id not in temas_anteriores:
            fallos.append(f"conexión con {conexion.tema_id}: no es un tema anterior")
        if conexion.por not in claves:
            fallos.append(f"conexión con {conexion.tema_id}: la entidad {conexion.por} no existe")
    return fallos


def _raiz_de_id(identificador: str) -> str:
    """Quita el género final de cada palabra: situado_en y situada_en dan lo mismo."""
    return re.sub(r"[ao]s?(?=_|$)", "", identificador)


def v18_ontologia(ontologia: Ontologia, temas: Sequence[TemaCargado]) -> list[str]:
    """La ontología crece sola, pero solo con lo que cumple estas reglas."""
    fallos: list[str] = []
    grafos = {t.id: t.grafo for t in temas if t.grafo is not None}
    clases = {c.id: c for c in ontologia.clases}

    for nombre, elementos in (("clase", ontologia.clases), ("relación", ontologia.relaciones)):
        ids = [e.id for e in elementos]
        if repetidos := sorted({i for i in ids if ids.count(i) > 1}):
            fallos.append(f"{nombre} repetida: {', '.join(repetidos)}")
        raices: dict[str, str] = {}
        for elemento in elementos:
            raiz = _raiz_de_id(elemento.id)
            if raiz in raices and raices[raiz] != elemento.id:
                fallos.append(f"{elemento.id} y {raices[raiz]} son casi la misma {nombre}")
            raices.setdefault(raiz, elemento.id)
        etiquetas: dict[str, str] = {}
        for elemento in elementos:
            clave = quitar_tildes(elemento.etiqueta).lower()
            if clave in etiquetas and etiquetas[clave] != elemento.id:
                fallos.append(f"{elemento.id} y {etiquetas[clave]} tienen la misma etiqueta")
            etiquetas.setdefault(clave, elemento.id)
        wikidata = [e.wikidata for e in elementos if e.wikidata]
        if repetidos := sorted({w for w in wikidata if wikidata.count(w) > 1}):
            fallos.append(f"dos {nombre}es con el mismo equivalente en Wikidata: {', '.join(repetidos)}")
        for elemento in elementos:
            if elemento.alta != "base" and elemento.alta not in grafos:
                fallos.append(f"{elemento.id}: el tema {elemento.alta} que la dio de alta no existe")

    raices_obligatorias = set(TIPOS_ENTIDAD)
    for clase in ontologia.clases:
        if clase.padre is None:
            if clase.id not in raices_obligatorias or clase.alta != "base":
                fallos.append(f"clase {clase.id}: solo los tipos de entidad van sin padre")
        elif clase.padre not in clases:
            fallos.append(f"clase {clase.id}: su padre {clase.padre} no existe")
        elif ontologia.ascendientes(clase.id)[-1] not in raices_obligatorias:
            fallos.append(f"clase {clase.id}: forma un ciclo o no llega a un tipo de entidad")
    if faltan := raices_obligatorias - set(clases):
        fallos.append(f"faltan las clases raíz {', '.join(sorted(faltan))}")

    for relacion in ontologia.relaciones:
        if relacion.wikidata is None and relacion.id != RELACION_GENERICA:
            fallos.append(f"relación {relacion.id}: necesita su propiedad de Wikidata")
        for extremo in [*relacion.dominio, *relacion.rango]:
            if extremo not in clases:
                fallos.append(f"relación {relacion.id}: la clase {extremo} no existe")
    if ontologia.relacion(RELACION_GENERICA) is None:
        fallos.append(f"falta la relación genérica {RELACION_GENERICA}")

    # Lo nuevo entra con el tema que lo usa: nada se añade «por si acaso».
    for clase in ontologia.clases:
        grafo = grafos.get(clase.alta)
        if grafo is not None and not any(e.clase == clase.id for e in grafo.entidades):
            fallos.append(f"clase {clase.id}: el tema {clase.alta} no la usa")
    for relacion in ontologia.relaciones:
        grafo = grafos.get(relacion.alta)
        if grafo is not None and not any(r.tipo == relacion.id for r in grafo.relaciones):
            fallos.append(f"relación {relacion.id}: el tema {relacion.alta} no la usa")
    return fallos


def v17_publicacion(
    novedades: Novedades,
    claves: Mapping[str, Clave],
    temas: Sequence[TemaCargado],
    tests: Sequence[TestPublicado],
    base_url: str,
    existe: Mapping[str, bool],
) -> list[str]:
    """novedades.json y cada clave.json siguen la sección 15 y coinciden con lo publicado.

    `existe` dice, para cada dirección de novedades.json, si el archivo está en el sitio.
    """
    fallos = []
    por_id = {t.id: t for t in temas if t.tema is not None}
    for elemento in novedades.elementos:
        direcciones = [elemento.url]
        if isinstance(elemento, NovedadTema):
            direcciones += [elemento.pptx] + ([elemento.imagen] if elemento.imagen else [])
            cargado = por_id.get(elemento.id.removeprefix("tema:"))
            if cargado is None or cargado.tema is None:
                fallos.append(f"{elemento.id}: no es un tema publicado")
            elif cargado.tema.titulo != elemento.titulo or cargado.tema.numero != elemento.pieza:
                fallos.append(f"{elemento.id}: título o pieza no coinciden con tema.json")
            if elemento.imagen and not elemento.imagen_credito:
                fallos.append(f"{elemento.id}: la imagen va sin crédito")
        else:
            test_id = elemento.id.removeprefix("test:")
            if test_id not in {t.id for t in tests}:
                fallos.append(f"{elemento.id}: no es un test publicado")
        for direccion in direcciones:
            if not direccion.startswith(base_url):
                fallos.append(f"{elemento.id}: {direccion} no cuelga de {base_url}")
            elif not existe.get(direccion, False):
                fallos.append(f"{elemento.id}: {direccion} no está en el sitio")
    preguntas = {
        p.id: (t, p) for t in temas if t.preguntas is not None for p in t.preguntas.preguntas
    }
    for test in tests:
        clave = claves.get(test.id)
        if clave is None:
            fallos.append(f"test {test.id}: falta clave.json")
            continue
        # Lo publicado es el test sin las preguntas retiradas después (skill corregir).
        publicadas = [
            p for p in test.preguntas if p not in preguntas or not preguntas[p][1].retirada
        ]
        if [p.id for p in clave.preguntas] != publicadas or clave.fecha != test.fecha:
            fallos.append(f"test {test.id}: clave.json no coincide con tests.jsonl")
            continue
        for en_clave in clave.preguntas:
            tema_cargado, pregunta = preguntas[en_clave.id]
            tema = tema_cargado.tema
            esperado = (
                pregunta.correcta,
                tema_cargado.id,
                tema.categoria if tema else "",
                tema.ambito if tema else "",
                pregunta.dificultad,
                (test.fecha - tema.fecha).days if tema else -1,
            )
            obtenido = (
                en_clave.correcta,
                en_clave.tema_id,
                en_clave.categoria,
                en_clave.ambito,
                en_clave.dificultad,
                en_clave.edad_dias,
            )
            if esperado != obtenido:
                fallos.append(f"test {test.id}, {en_clave.id}: clave.json no coincide con el tema")
    return fallos


# ---------------------------------------------------------------------------
# Aplicación de las reglas
# ---------------------------------------------------------------------------


def _fallos(regla: str, donde: str, mensajes: Iterable[str]) -> list[Fallo]:
    return [Fallo(regla, donde, m) for m in mensajes]


def validar_tema(
    cargado: TemaCargado,
    config: Config,
    todos: Sequence[TemaCargado],
    hasta: str = "preguntas",
) -> list[Fallo]:
    """Valida un tema hasta el paso indicado (incluido)."""
    if hasta not in PASOS:
        raise ValueError(f"paso desconocido: {hasta}; usa uno de {', '.join(PASOS)}")
    pasos = list(PASOS)[: list(PASOS).index(hasta) + 1]
    donde = cargado.id
    fallos = _fallos("FORMATO", donde, cargado.errores_formato)
    for paso in pasos:
        if not cargado.presente(paso):
            fallos.append(Fallo("FORMATO", donde, f"falta {paso}.json"))
    if fallos:
        return fallos

    sistema = config.sistema
    tema, dosier, verificacion = cargado.tema, cargado.dosier, cargado.verificacion
    grafo, presentacion, preguntas = cargado.grafo, cargado.presentacion, cargado.preguntas
    assert tema is not None

    if tema.id != cargado.id:
        fallos.append(Fallo("FORMATO", donde, f"tema.json dice {tema.id}, pero la carpeta es otra"))
    if tema.ambito not in sistema.temas.ambitos or tema.categoria not in sistema.temas.categorias:
        fallos.append(Fallo("FORMATO", donde, "ámbito o categoría desconocidos"))
    for paso in pasos[1:]:
        modelo = getattr(cargado, paso)
        if modelo.tema_id != cargado.id:
            fallos.append(Fallo("FORMATO", donde, f"{paso}.json tiene otro tema_id"))

    if dosier is None:
        return fallos
    nivel_de_dominio = config.fuentes.nivel_de_dominio()
    fuentes_extra = (
        {a.id: a.fuentes_nuevas for a in verificacion.afirmaciones} if verificacion else {}
    )
    revisables = (
        [a for a in dosier.afirmaciones if a.id in verificacion.validas()]
        if verificacion
        else dosier.afirmaciones
    )
    fallos += _fallos(
        "V01",
        f"{donde}/dosier",
        v01_fuentes_minimas(revisables, sistema.verificacion.fuentes_minimas, fuentes_extra),
    )
    todas_las_fuentes = [(f"{a.id}", f) for a in dosier.afirmaciones for f in a.fuentes] + [
        (f"{i} (nueva)", f) for i, lista in fuentes_extra.items() for f in lista
    ]
    fallos += _fallos("V02", f"{donde}/dosier", v02_dominios(todas_las_fuentes, nivel_de_dominio))
    fallos += _fallos("V03", f"{donde}/dosier", v03_cifras(dosier.afirmaciones))
    fallos += _fallos("V10", f"{donde}/dosier", v10_posturas(dosier, verificacion, presentacion))

    if verificacion is None:
        return fallos
    fallos += _fallos("V04", f"{donde}/verificacion", v04_veredictos(dosier, verificacion))
    fallos += _fallos(
        "V05",
        f"{donde}/verificacion",
        v05_descartadas(verificacion, sistema.verificacion.max_descartadas),
    )

    if grafo is None:
        return fallos
    anteriores = [t.id for t in todos if t.id < cargado.id]
    try:
        ontologia = leer_ontologia(cargado.carpeta.parent.parent)
    except ValueError as error:
        return fallos + [Fallo("V18", "ontologia", str(error))]
    fallos += _fallos(
        "V16", f"{donde}/grafo", v16_grafo(grafo, verificacion, anteriores, ontologia)
    )

    if presentacion is None:
        return fallos
    lugar = f"{donde}/presentacion"
    fallos += _fallos("V06", lugar, v06_estructura(presentacion, sistema.presentacion, grafo))
    fallos += _fallos("V07", lugar, v07_respaldo(presentacion, verificacion))
    fallos += _fallos(
        "V08", lugar, v08_visuales(presentacion, sistema.presentacion)
    )
    fallos += _fallos("V09", lugar, v09_imagenes(presentacion, cargado.carpeta))
    if any(d.tipo == "conexiones" for d in presentacion.diapositivas) and not grafo.conexiones:
        fallos.append(
            Fallo("V07", lugar, "hay diapositiva de conexiones, pero grafo.json no tiene")
        )

    if preguntas is None:
        return fallos
    lugar = f"{donde}/preguntas"
    fallos += _fallos(
        "V11",
        lugar,
        v11_preguntas(
            preguntas,
            tema,
            verificacion,
            presentacion,
            sistema.preguntas.por_tema,
            sistema.preguntas.opciones,
        ),
    )
    fallos += _fallos("V12", lugar, v12_correcta_larga(preguntas.preguntas))
    resto = [
        p
        for t in todos
        if t.id != cargado.id and t.preguntas is not None
        for p in t.preguntas.preguntas
    ]
    fallos += _fallos("V13", lugar, v13_comodines_y_repetidas(preguntas.preguntas, resto))
    return fallos


def validar_coherencia(
    carpeta_datos: Path, config: Config, temas: Sequence[TemaCargado]
) -> list[Fallo]:
    """Catálogo, tests y correcciones frente a los temas."""
    fallos: list[Fallo] = []
    sistema = config.sistema
    try:
        catalogo = leer_catalogo(carpeta_datos / "catalogo.csv")
    except ValueError as error:
        return [Fallo("CATALOGO", "catalogo.csv", str(error))]
    ids = [f.id for f in catalogo]
    if len(ids) != len(set(ids)):
        fallos.append(Fallo("CATALOGO", "catalogo.csv", "hay ids repetidos"))
    usados = {t.tema.catalogo_id for t in temas if t.tema}
    for fila in catalogo:
        if fila.estado not in ESTADOS_CATALOGO:
            fallos.append(Fallo("CATALOGO", fila.id, f"estado desconocido «{fila.estado}»"))
        if (
            fila.ambito not in sistema.temas.ambitos
            or fila.categoria not in sistema.temas.categorias
        ):
            fallos.append(Fallo("CATALOGO", fila.id, "ámbito o categoría desconocidos"))
        if (fila.estado == "publicado") != (fila.id in usados):
            fallos.append(
                Fallo("CATALOGO", fila.id, "solo está publicado el tema que tiene carpeta")
            )
        if fila.estado == "descartado" and not fila.motivo.strip():
            fallos.append(Fallo("CATALOGO", fila.id, "un tema descartado lleva motivo"))
    if catalogo and (sin_fila := usados - set(ids)):
        fallos.append(Fallo("CATALOGO", "catalogo.csv", f"temas sin fila: {', '.join(sin_fila)}"))

    try:
        tests = leer_tests(carpeta_datos)
        leer_correcciones(carpeta_datos)
    except ValueError as error:
        return fallos + [Fallo("FORMATO", "jsonl", str(error))]
    preguntas = {p.id for t in temas if t.preguntas is not None for p in t.preguntas.preguntas}
    for test in tests:
        if faltan := [i for i in test.preguntas if i not in preguntas]:
            fallos.append(
                Fallo("FORMATO", f"test {test.id}", f"preguntas que no existen: {faltan}")
            )
    test_ids = [t.id for t in tests]
    if len(test_ids) != len(set(test_ids)):
        fallos.append(Fallo("FORMATO", "tests.jsonl", "hay tests repetidos"))
    return fallos


def validar_ontologia(carpeta_datos: Path, temas: Sequence[TemaCargado]) -> list[Fallo]:
    """V18; sin ontologia.json solo falla si ya hay grafos."""
    if not any(t.grafo is not None for t in temas) and not (carpeta_datos / "ontologia.json").exists():
        return []
    try:
        ontologia = leer_ontologia(carpeta_datos)
    except ValueError as error:
        return [Fallo("V18", "ontologia", str(error))]
    return _fallos("V18", "ontologia", v18_ontologia(ontologia, temas))


def validar_todo(carpeta_datos: Path, config: Config) -> list[Fallo]:
    temas = cargar_temas(carpeta_datos)
    fallos: list[Fallo] = []
    for cargado in temas:
        fallos += validar_tema(cargado, config, temas)
    fallos += _fallos("V14", "temas", v14_qid_unicos([t.tema for t in temas if t.tema]))
    texto = (config.raiz / "config" / "dominios_permitidos.txt").read_text(encoding="utf-8")
    fallos += _fallos("V15", "config", v15_dominios_permitidos(texto, config.fuentes))
    fallos += validar_ontologia(carpeta_datos, temas)
    fallos += validar_coherencia(carpeta_datos, config, temas)
    return fallos


def validar_sitio(carpeta_sitio: Path, carpeta_datos: Path, base_url: str) -> list[Fallo]:
    """V17 sobre un sitio ya construido."""
    temas = cargar_temas(carpeta_datos)
    tests = leer_tests(carpeta_datos)
    try:
        novedades = Novedades.model_validate_json((carpeta_sitio / "novedades.json").read_bytes())
    except (OSError, ValidationError) as error:
        detalle = (
            "; ".join(describir_error_validacion(error))
            if isinstance(error, ValidationError)
            else str(error)
        )
        return [Fallo("V17", "novedades.json", detalle)]
    claves: dict[str, Clave] = {}
    for test in tests:
        ruta = carpeta_sitio / "tests" / test.id / "clave.json"
        if ruta.exists():
            try:
                claves[test.id] = Clave.model_validate(json.loads(ruta.read_text("utf-8")))
            except ValidationError as error:
                detalle = "; ".join(describir_error_validacion(error))
                return [Fallo("V17", f"tests/{test.id}/clave.json", detalle)]
    existe = {}
    for elemento in novedades.elementos:
        direcciones = [elemento.url]
        if isinstance(elemento, NovedadTema):
            direcciones += [elemento.pptx] + ([elemento.imagen] if elemento.imagen else [])
        for direccion in direcciones:
            relativa = direccion.removeprefix(base_url)
            ruta = carpeta_sitio / relativa
            existe[direccion] = (
                (ruta / "index.html").is_file()
                if relativa.endswith("/") or not relativa
                else ruta.is_file()
            )
    mensajes = v17_publicacion(novedades, claves, temas, tests, base_url, existe)
    return _fallos("V17", "sitio", mensajes)
