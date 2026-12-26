"""Órdenes de consulta: conexiones, estado, auditoría y base de datos SQLite."""

from __future__ import annotations

import math
import sqlite3
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from cultura.config import Config
from cultura.datos import (
    TemaCargado,
    leer_auditorias,
    leer_catalogo,
    leer_tests,
    normalizar,
    ontologia_o_vacia,
)
from cultura.modelos import Grafo, Ontologia, clave_global
from cultura.seleccion import calcular_semilla

LIMITE_AVISO_SITIO = 800 * 1024 * 1024
DIAS_CATALOGO = 180
HOLGURA_CATALOGO = 1.3


# ---------------------------------------------------------------------------
# Conexiones
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Coincidencia:
    tema_id: str
    titulo: str
    entidades: list[tuple[str, str]]  # (clave propia, nombre)


def clave_entidad(qid: str | None, nombre: str) -> str:
    return qid or f"nombre:{normalizar(nombre)}"


def buscar_conexiones(tema: TemaCargado, temas: Sequence[TemaCargado]) -> list[Coincidencia]:
    """Temas anteriores que comparten entidades (por qid o, si falta, por nombre)."""
    if tema.grafo is None:
        raise ValueError(f"{tema.id} todavía no tiene grafo.json")
    propias = {clave_entidad(e.qid, e.nombre): e for e in tema.grafo.entidades}
    coincidencias = []
    for otro in temas:
        if otro.id >= tema.id or otro.grafo is None:
            continue
        ajenas = {clave_entidad(e.qid, e.nombre) for e in otro.grafo.entidades}
        comunes = [(propias[c].clave, propias[c].nombre) for c in propias if c in ajenas]
        if comunes:
            titulo = otro.tema.titulo if otro.tema else otro.id
            coincidencias.append(Coincidencia(otro.id, titulo, comunes))
    return sorted(coincidencias, key=lambda c: -len(c.entidades))


# ---------------------------------------------------------------------------
# Estado
# ---------------------------------------------------------------------------


def tamano_objetivo_celda(peso_ambito: float, peso_categoria: float) -> int:
    """Temas por celda para unos seis meses (sección 5)."""
    return max(3, math.ceil(HOLGURA_CATALOGO * DIAS_CATALOGO * peso_ambito * peso_categoria))


def tamano_carpeta(carpeta: Path) -> int:
    if not carpeta.exists():
        return 0
    return sum(r.stat().st_size for r in carpeta.rglob("*") if r.is_file())


def informe_estado(
    carpeta_datos: Path, config: Config, temas: Sequence[TemaCargado], carpeta_sitio: Path
) -> list[str]:
    parametros = config.sistema.temas
    catalogo = leer_catalogo(carpeta_datos / "catalogo.csv")
    lineas = []
    publicados = [t.tema for t in temas if t.tema]
    total = len(publicados)
    lineas.append(f"Temas sorteados: {total}")
    lineas.append("")
    lineas.append(f"{'ámbito':<22}{'real':>6}{'objetivo':>10}{'pendientes':>12}")
    pendientes = Counter(f.ambito for f in catalogo if f.estado == "pendiente")
    reales = Counter(t.ambito for t in publicados)
    avisos = []
    for ambito, peso in parametros.ambitos.items():
        lineas.append(
            f"{ambito:<22}{reales[ambito]:>6}{peso * total:>10.1f}{pendientes[ambito]:>12}"
        )
        if pendientes[ambito] < parametros.minimo_pendientes_por_ambito:
            avisos.append(
                f"AVISO: quedan {pendientes[ambito]} temas pendientes en {ambito}; "
                f"el mínimo es {parametros.minimo_pendientes_por_ambito}: lanza el curador"
            )
    lineas.append("")
    lineas.append(f"{'categoría':<22}{'real':>6}{'objetivo':>10}")
    reales_cat = Counter(t.categoria for t in publicados)
    for categoria, peso in parametros.categorias.items():
        lineas.append(f"{categoria:<22}{reales_cat[categoria]:>6}{peso * total:>10.1f}")

    lineas.append("")
    lineas.append("Catálogo por celda (pendientes / objetivo para seis meses):")
    celdas = Counter((f.ambito, f.categoria) for f in catalogo if f.estado == "pendiente")
    for ambito, peso_a in parametros.ambitos.items():
        partes = [
            f"{categoria[:4]} {celdas[(ambito, categoria)]}/{tamano_objetivo_celda(peso_a, peso_c)}"
            for categoria, peso_c in parametros.categorias.items()
        ]
        lineas.append(f"  {ambito:<22}" + "  ".join(partes))

    incompletos = [t.id for t in temas if not t.presente("preguntas")]
    if incompletos:
        avisos.append(f"Temas a medias: {', '.join(incompletos)}")
    banco = sum(len(t.preguntas.preguntas) for t in temas if t.preguntas)
    lineas.append("")
    lineas.append(
        f"Preguntas en el banco: {banco}; tests publicados: {len(leer_tests(carpeta_datos))}"
    )
    tamano = tamano_carpeta(carpeta_sitio)
    lineas.append(f"Tamaño del sitio: {tamano / 1024 / 1024:.1f} MB (límite de Pages: 1 GB)")
    if tamano >= LIMITE_AVISO_SITIO:
        avisos.append("AVISO: el sitio pasa de 800 MB: mueve los PPTX antiguos a GitHub Releases")
    return lineas + ([""] + avisos if avisos else [])


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AfirmacionAuditable:
    tema_id: str
    id: str
    texto: str
    urls: list[str]


def afirmaciones_publicadas(
    temas: Sequence[TemaCargado], desde: date | None
) -> list[AfirmacionAuditable]:
    resultado = []
    for cargado in temas:
        if cargado.tema is None or cargado.verificacion is None or cargado.dosier is None:
            continue
        if desde is not None and cargado.tema.fecha <= desde:
            continue
        if not cargado.presente("preguntas"):
            continue
        fuentes = {a.id: [f.url for f in a.fuentes] for a in cargado.dosier.afirmaciones}
        for afirmacion in cargado.verificacion.validas().values():
            urls = fuentes.get(afirmacion.id, []) + [f.url for f in afirmacion.fuentes_nuevas]
            resultado.append(
                AfirmacionAuditable(cargado.id, afirmacion.id, afirmacion.texto_final, urls)
            )
    return resultado


def muestra_auditoria(
    carpeta_datos: Path, temas: Sequence[TemaCargado], n: int, hoy: date
) -> tuple[int, list[AfirmacionAuditable]]:
    """Muestra aleatoria simple sin reemplazo de lo publicado desde la última auditoría.

    La semilla sale de la fecha, así que repetir la orden el mismo día da la misma muestra.
    """
    auditorias = leer_auditorias(carpeta_datos)
    desde = max((a.fecha for a in auditorias), default=None)
    poblacion = afirmaciones_publicadas(temas, desde)
    semilla = calcular_semilla(hoy, "auditoria")
    generador = np.random.default_rng(semilla)
    tamano = min(n, len(poblacion))
    if tamano == 0:
        return semilla, []
    indices = generador.choice(len(poblacion), size=tamano, replace=False)
    return semilla, [poblacion[int(i)] for i in indices]


# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

ESQUEMA = """
CREATE TABLE temas (id TEXT PRIMARY KEY, numero INTEGER, fecha TEXT, titulo TEXT,
  pregunta TEXT, qid TEXT, ambito TEXT, categoria TEXT, completo INTEGER);
CREATE TABLE afirmaciones (tema_id TEXT, id TEXT, texto TEXT, tipo TEXT, nucleo INTEGER,
  caduca INTEGER, veredicto TEXT, texto_final TEXT, PRIMARY KEY (tema_id, id));
CREATE TABLE fuentes (tema_id TEXT, afirmacion_id TEXT, url TEXT, titulo TEXT, editor TEXT,
  nivel INTEGER, consultada TEXT);
CREATE TABLE preguntas (id TEXT PRIMARY KEY, tema_id TEXT, enunciado TEXT, correcta TEXT,
  dificultad TEXT, diapositiva INTEGER, caduca INTEGER, retirada INTEGER);
CREATE TABLE apariciones (test_id TEXT, fecha TEXT, pregunta_id TEXT, posicion INTEGER);
CREATE TABLE relaciones (tema_id TEXT, origen TEXT, origen_qid TEXT, tipo TEXT, destino TEXT,
  destino_qid TEXT, afirmacion_id TEXT, origen_id TEXT, destino_id TEXT);
CREATE TABLE entidades (id TEXT, tema_id TEXT, clave TEXT, qid TEXT, nombre TEXT, tipo TEXT,
  clase TEXT, PRIMARY KEY (tema_id, clave));
CREATE TABLE clases (id TEXT PRIMARY KEY, etiqueta TEXT, padre TEXT, wikidata TEXT,
  descripcion TEXT, alta TEXT);
CREATE TABLE tipos_relacion (id TEXT PRIMARY KEY, etiqueta TEXT, wikidata TEXT, dominio TEXT,
  rango TEXT, descripcion TEXT, alta TEXT);
CREATE INDEX entidades_por_id ON entidades (id);
CREATE INDEX relaciones_por_origen ON relaciones (origen_id);
CREATE INDEX relaciones_por_destino ON relaciones (destino_id);
"""


def crear_bd(ruta: Path, carpeta_datos: Path, temas: Sequence[TemaCargado]) -> None:
    ruta.unlink(missing_ok=True)
    conexion = sqlite3.connect(ruta)
    try:
        conexion.executescript(ESQUEMA)
        for cargado in temas:
            tema = cargado.tema
            if tema is None:
                continue
            conexion.execute(
                "INSERT INTO temas VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    tema.id,
                    tema.numero,
                    tema.fecha.isoformat(),
                    tema.titulo,
                    tema.pregunta,
                    tema.qid,
                    tema.ambito,
                    tema.categoria,
                    int(cargado.presente("preguntas")),
                ),
            )
            veredictos = (
                {a.id: a for a in cargado.verificacion.afirmaciones} if cargado.verificacion else {}
            )
            for afirmacion in cargado.dosier.afirmaciones if cargado.dosier else []:
                verificada = veredictos.get(afirmacion.id)
                conexion.execute(
                    "INSERT INTO afirmaciones VALUES (?,?,?,?,?,?,?,?)",
                    (
                        tema.id,
                        afirmacion.id,
                        afirmacion.texto,
                        afirmacion.tipo,
                        int(afirmacion.nucleo),
                        int(afirmacion.caduca),
                        verificada.veredicto if verificada else None,
                        verificada.texto_final if verificada else None,
                    ),
                )
                nuevas = verificada.fuentes_nuevas if verificada else []
                for fuente in [*afirmacion.fuentes, *nuevas]:
                    conexion.execute(
                        "INSERT INTO fuentes VALUES (?,?,?,?,?,?,?)",
                        (
                            tema.id,
                            afirmacion.id,
                            fuente.url,
                            fuente.titulo,
                            fuente.editor,
                            fuente.nivel,
                            fuente.consultada.isoformat(),
                        ),
                    )
            for pregunta in cargado.preguntas.preguntas if cargado.preguntas else []:
                conexion.execute(
                    "INSERT INTO preguntas VALUES (?,?,?,?,?,?,?,?)",
                    (
                        pregunta.id,
                        tema.id,
                        pregunta.enunciado,
                        pregunta.opciones[pregunta.correcta],
                        pregunta.dificultad,
                        pregunta.diapositiva,
                        int(pregunta.caduca),
                        int(pregunta.retirada),
                    ),
                )
            if cargado.grafo:
                entidades = {e.clave: e for e in cargado.grafo.entidades}
                for entidad in cargado.grafo.entidades:
                    conexion.execute(
                        "INSERT INTO entidades VALUES (?,?,?,?,?,?,?)",
                        (
                            clave_global(tema.id, entidad),
                            tema.id,
                            entidad.clave,
                            entidad.qid,
                            entidad.nombre,
                            entidad.tipo,
                            entidad.clase_efectiva,
                        ),
                    )
                for relacion in cargado.grafo.relaciones:
                    origen, destino = (
                        entidades.get(relacion.origen),
                        entidades.get(relacion.destino),
                    )
                    conexion.execute(
                        "INSERT INTO relaciones VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            tema.id,
                            origen.nombre if origen else relacion.origen,
                            origen.qid if origen else None,
                            relacion.tipo,
                            destino.nombre if destino else relacion.destino,
                            destino.qid if destino else None,
                            relacion.afirmacion,
                            clave_global(tema.id, origen) if origen else None,
                            clave_global(tema.id, destino) if destino else None,
                        ),
                    )
        ontologia = ontologia_o_vacia(carpeta_datos)
        for clase in ontologia.clases:
            conexion.execute(
                "INSERT INTO clases VALUES (?,?,?,?,?,?)",
                (clase.id, clase.etiqueta, clase.padre, clase.wikidata, clase.descripcion, clase.alta),
            )
        for tipo in ontologia.relaciones:
            conexion.execute(
                "INSERT INTO tipos_relacion VALUES (?,?,?,?,?,?,?)",
                (
                    tipo.id, tipo.etiqueta, tipo.wikidata, ",".join(tipo.dominio),
                    ",".join(tipo.rango), tipo.descripcion, tipo.alta,
                ),
            )
        for test in leer_tests(carpeta_datos):
            for posicion, pregunta_id in enumerate(test.preguntas, start=1):
                conexion.execute(
                    "INSERT INTO apariciones VALUES (?,?,?,?)",
                    (test.id, test.fecha.isoformat(), pregunta_id, posicion),
                )
        conexion.commit()
    finally:
        conexion.close()


def texto_ontologia(ontologia: Ontologia, grafos: Sequence[Grafo]) -> str:
    """Clases en árbol y relaciones con dominio, rango, Wikidata y número de usos."""
    usos_clase = Counter(e.clase_efectiva for g in grafos for e in g.entidades)
    usos_relacion = Counter(r.tipo for g in grafos for r in g.relaciones)
    lineas = ["Clases (usos):"]

    def rama(padre: str | None, nivel: int) -> None:
        for clase in sorted((c for c in ontologia.clases if c.padre == padre), key=lambda c: c.id):
            lineas.append(
                f"{'  ' * nivel}- {clase.id} «{clase.etiqueta}» {clase.wikidata} "
                f"({usos_clase[clase.id]})"
            )
            rama(clase.id, nivel + 1)

    rama(None, 1)
    lineas += ["", "Relaciones (usos): origen → destino"]
    for relacion in sorted(ontologia.relaciones, key=lambda r: r.id):
        lineas.append(
            f"  - {relacion.id} «{relacion.etiqueta}» {relacion.wikidata or 'sin Wikidata'} "
            f"({usos_relacion[relacion.id]}): {' | '.join(relacion.dominio)} → "
            f"{' | '.join(relacion.rango)}"
        )
    return "\n".join(lineas)
