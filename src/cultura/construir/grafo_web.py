"""Página del grafo: las entidades de todos los temas, unidas, y su sitio en el plano.

Una entidad con `qid` es la misma en todos los temas que la nombran; sin `qid`, es de su tema.
La disposición se calcula aquí, con una semilla fija, en dos niveles para que escale:

1. Los temas se colocan con un algoritmo de fuerzas (Fruchterman y Reingold): dos temas que
   comparten entidades se atraen, y todos se repelen.
2. Las entidades de cada tema se colocan igual, dentro de un círculo alrededor de su tema.
   Una entidad que está en varios temas queda en el punto medio de sus posiciones, y así
   hace de puente entre ellos.

Repeler todos los nodos con todos cuesta O(n²); con miles de entidades al cabo de los años
eso sería lento. Así cada nivel trabaja con unas decenas o cientos de puntos.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from jinja2 import Environment

from cultura.construir.tests_web import json_para_html
from cultura.construir.vista import VistaTema
from cultura.datos import TemaCargado
from cultura.modelos import Grafo, Ontologia, Presentacion, clave_global

ANCHO_LIENZO = 1600.0
ALTO_LIENZO = 1000.0
MARGEN_LIENZO = 60.0
RADIO_TEMA = 1.0          # radio del círculo de entidades de un tema, en unidades del plano
SEPARACION_TEMAS = 2.6    # distancia típica entre temas, en las mismas unidades
DISTANCIA_MINIMA_TEMAS = 2 * RADIO_TEMA * 1.15 * 1.12  # dos círculos y un hueco
MUCHAS_ENTIDADES = 30     # por debajo se ven todos los nombres sin acercarse
SEMILLA = 20261226
NOMBRES_TIPO = {
    "persona": "Persona",
    "lugar": "Lugar",
    "obra": "Obra",
    "hecho": "Hecho",
    "organizacion": "Organización",
    "concepto": "Concepto",
}


@dataclass
class TemaEnGrafo:
    id: str
    titulo: str
    pieza: int
    sala: str
    color: str
    x: float = 0.0
    y: float = 0.0


@dataclass
class NodoGrafo:
    id: str
    nombre: str
    tipo: str
    qid: str | None
    clase: str = ""  # clase de la ontología; vacía, la del tipo
    temas: list[str] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0

    @property
    def es_puente(self) -> bool:
        return len(self.temas) > 1


@dataclass(frozen=True)
class AristaGrafo:
    origen: str
    destino: str
    tipo: str
    tema_id: str
    frase: str
    diapositiva: int | None


@dataclass
class GrafoGlobal:
    temas: dict[str, TemaEnGrafo]
    nodos: dict[str, NodoGrafo]
    aristas: list[AristaGrafo]
    radio_halo: float = 0.0  # radio, en el lienzo, del círculo que rodea cada tema


@dataclass(frozen=True)
class EntradaGrafo:
    """Lo que la página necesita de un tema publicado."""

    tema: TemaEnGrafo
    grafo: Grafo
    textos: dict[str, str]          # id de afirmación → texto publicado
    diapositivas: dict[str, int]    # id de afirmación → primera diapositiva que la usa


def nombre_de_relacion(tipo: str, ontologia: Ontologia | None = None) -> str:
    definida = ontologia.relacion(tipo) if ontologia else None
    return definida.etiqueta if definida else tipo.replace("_", " ")


def nombre_de_clase(nodo: NodoGrafo, ontologia: Ontologia | None = None) -> str:
    definida = ontologia.clase(nodo.clase) if ontologia and nodo.clase else None
    return definida.etiqueta if definida else NOMBRES_TIPO[nodo.tipo]


def primera_diapositiva(presentacion: Presentacion) -> dict[str, int]:
    """Para cada afirmación, la primera diapositiva (contando desde 1) que la muestra."""
    donde: dict[str, int] = {}
    for numero, diapositiva in enumerate(presentacion.diapositivas, start=1):
        ids = [*diapositiva.afirmaciones]
        for elemento in diapositiva.elementos():
            ids.extend(elemento.afirmaciones)
        for afirmacion in ids:
            donde.setdefault(afirmacion, numero)
    return donde


def unir_grafos(entradas: Sequence[EntradaGrafo]) -> GrafoGlobal:
    """Junta los grafos de todos los temas; las relaciones repetidas se quedan una vez."""
    temas: dict[str, TemaEnGrafo] = {}
    nodos: dict[str, NodoGrafo] = {}
    aristas: list[AristaGrafo] = []
    vistas: set[tuple[str, str, str]] = set()
    for entrada in entradas:
        tema_id = entrada.tema.id
        temas[tema_id] = entrada.tema
        por_clave: dict[str, str] = {}
        for entidad in entrada.grafo.entidades:
            clave = clave_global(tema_id, entidad)
            por_clave[entidad.clave] = clave
            nodo = nodos.setdefault(
                clave, NodoGrafo(clave, entidad.nombre, entidad.tipo, entidad.qid, entidad.clase_efectiva)
            )
            if tema_id not in nodo.temas:
                nodo.temas.append(tema_id)
        for relacion in entrada.grafo.relaciones:
            origen, destino = por_clave.get(relacion.origen), por_clave.get(relacion.destino)
            frase = entrada.textos.get(relacion.afirmacion)
            if origen is None or destino is None or frase is None or origen == destino:
                continue
            firma = (origen, destino, relacion.tipo)
            if firma in vistas:
                continue
            vistas.add(firma)
            aristas.append(
                AristaGrafo(
                    origen, destino, relacion.tipo, tema_id, frase,
                    entrada.diapositivas.get(relacion.afirmacion),
                )
            )
    return GrafoGlobal(temas, nodos, aristas)


def disposicion_fuerzas(
    n: int, enlaces: Sequence[tuple[int, int, float]], semilla: int, iteraciones: int = 300
) -> np.ndarray:
    """Fruchterman y Reingold con una pequeña gravedad hacia el centro.

    Devuelve un array (n, 2) centrado en el origen y con radio máximo 1.
    """
    if n == 0:
        return np.zeros((0, 2))
    if n == 1:
        return np.zeros((1, 2))
    aleatorio = np.random.default_rng(semilla)
    posiciones = aleatorio.uniform(-1.0, 1.0, size=(n, 2))
    k = np.sqrt(4.0 / n)  # distancia ideal para un cuadrado de lado 2
    temperatura = 0.2
    enfriamiento = temperatura / (iteraciones + 1)
    if enlaces:
        origen = np.array([a for a, _, _ in enlaces])
        destino = np.array([b for _, b, _ in enlaces])
        peso = np.array([w for _, _, w in enlaces], dtype=float)
    for _ in range(iteraciones):
        delta = posiciones[:, None, :] - posiciones[None, :, :]
        distancia = np.linalg.norm(delta, axis=-1)
        np.fill_diagonal(distancia, 1.0)
        distancia = np.maximum(distancia, 1e-3)
        repulsion = (k * k / distancia**2)[:, :, None] * delta
        np.einsum("iik->ik", repulsion)[:] = 0.0
        desplazamiento = repulsion.sum(axis=1)
        if enlaces:
            tramo = posiciones[origen] - posiciones[destino]
            largo = np.maximum(np.linalg.norm(tramo, axis=1), 1e-3)
            atraccion = (peso * largo / k)[:, None] * tramo
            np.add.at(desplazamiento, origen, -atraccion)
            np.add.at(desplazamiento, destino, atraccion)
        desplazamiento -= 0.05 * posiciones / k  # gravedad: los sueltos no se alejan sin fin
        largo_paso = np.maximum(np.linalg.norm(desplazamiento, axis=1), 1e-9)
        paso = np.minimum(largo_paso, temperatura)
        posiciones += desplazamiento / largo_paso[:, None] * paso[:, None]
        temperatura -= enfriamiento
    posiciones -= posiciones.mean(axis=0)
    radio = float(np.max(np.linalg.norm(posiciones, axis=1)))
    return posiciones / radio if radio > 0 else posiciones


def separar(
    puntos: np.ndarray, minimo: float, pasadas: int = 80, radio_maximo: float | None = 1.0
) -> np.ndarray:
    """Aparta los puntos que quedan a menos de `minimo`; con `radio_maximo`, sin salir de él."""
    puntos = puntos.copy()
    n = len(puntos)
    if n < 2:
        return puntos
    for _ in range(pasadas):
        delta = puntos[:, None, :] - puntos[None, :, :]
        distancia = np.linalg.norm(delta, axis=-1)
        np.fill_diagonal(distancia, np.inf)
        solape = np.clip(minimo - distancia, 0.0, None)
        if not solape.any():
            break
        direccion = delta / np.maximum(distancia, 1e-9)[:, :, None]
        puntos += 0.5 * (solape[:, :, None] * direccion).sum(axis=1)
        if radio_maximo is not None:
            largo = np.linalg.norm(puntos, axis=1)
            fuera = largo > radio_maximo
            puntos[fuera] *= (radio_maximo / largo[fuera])[:, None]
    return puntos


def colocar(grafo: GrafoGlobal, semilla: int = SEMILLA) -> None:
    """Da a cada tema y a cada entidad su posición en el lienzo."""
    ids_temas = sorted(grafo.temas)
    if not ids_temas:
        return
    indice_tema = {tema_id: i for i, tema_id in enumerate(ids_temas)}
    compartidas: dict[tuple[int, int], float] = defaultdict(float)
    for nodo in grafo.nodos.values():
        for i, a in enumerate(nodo.temas):
            for b in nodo.temas[i + 1:]:
                par = tuple(sorted((indice_tema[a], indice_tema[b])))
                compartidas[(par[0], par[1])] += 1.0
    centros = disposicion_fuerzas(
        len(ids_temas), [(a, b, w) for (a, b), w in sorted(compartidas.items())], semilla
    )
    centros *= SEPARACION_TEMAS * np.sqrt(len(ids_temas)) / 2
    # Compartir entidades acerca los temas, pero sus círculos nunca se pisan.
    centros = separar(centros, DISTANCIA_MINIMA_TEMAS, pasadas=400, radio_maximo=None)
    for tema_id, (x, y) in zip(ids_temas, centros, strict=True):
        grafo.temas[tema_id].x, grafo.temas[tema_id].y = float(x), float(y)

    locales: dict[str, list[np.ndarray]] = defaultdict(list)
    for numero, tema_id in enumerate(ids_temas):
        miembros = sorted(nodo.id for nodo in grafo.nodos.values() if tema_id in nodo.temas)
        indice = {clave: i for i, clave in enumerate(miembros)}
        enlaces = [
            (indice[a.origen], indice[a.destino], 1.0)
            for a in grafo.aristas
            if a.tema_id == tema_id and a.origen in indice and a.destino in indice
        ]
        puntos = disposicion_fuerzas(len(miembros), enlaces, semilla + numero + 1, 200)
        puntos = separar(puntos, min(0.42, 2.6 / np.sqrt(max(len(miembros), 1))), pasadas=200)
        centro = np.array([grafo.temas[tema_id].x, grafo.temas[tema_id].y])
        for clave, punto in zip(miembros, puntos, strict=True):
            locales[clave].append(centro + RADIO_TEMA * punto)
    for clave, nodo in grafo.nodos.items():
        nodo.x, nodo.y = (float(v) for v in np.mean(locales[clave], axis=0))
    escala = _ajustar_al_lienzo(grafo)
    grafo.radio_halo = round(RADIO_TEMA * escala * 1.15, 1)


def _ajustar_al_lienzo(grafo: GrafoGlobal) -> float:
    """Escala y centra todo en el lienzo, con margen para el círculo de cada tema."""
    # Los círculos de los temas sobresalen de su centro: se cuentan en la caja.
    borde = RADIO_TEMA * 1.15
    xs = [n.x for n in grafo.nodos.values()] + [v for t in grafo.temas.values() for v in (t.x - borde, t.x + borde)]
    ys = [n.y for n in grafo.nodos.values()] + [v for t in grafo.temas.values() for v in (t.y - borde, t.y + borde)]
    ancho, alto = max(xs) - min(xs), max(ys) - min(ys)
    if max(ancho, alto) < 1e-6:  # un solo punto: al centro
        escala = 1.0
    else:
        escala = min(
            (ANCHO_LIENZO - 2 * MARGEN_LIENZO) / max(ancho, 1e-6),
            (ALTO_LIENZO - 2 * MARGEN_LIENZO) / max(alto, 1e-6),
        )
    desplazamiento_x = (ANCHO_LIENZO - ancho * escala) / 2 - min(xs) * escala
    desplazamiento_y = (ALTO_LIENZO - alto * escala) / 2 - min(ys) * escala
    puntos: list[NodoGrafo | TemaEnGrafo] = [*grafo.nodos.values(), *grafo.temas.values()]
    for punto in puntos:
        punto.x = round(punto.x * escala + desplazamiento_x, 1)
        punto.y = round(punto.y * escala + desplazamiento_y, 1)
    return escala


def entrada_de_tema(vista: VistaTema, cargado: TemaCargado) -> EntradaGrafo | None:
    if cargado.grafo is None or cargado.verificacion is None or cargado.presentacion is None:
        return None
    textos = {clave: a.texto_final for clave, a in cargado.verificacion.validas().items()}
    tema = TemaEnGrafo(vista.id, vista.tema.titulo, vista.tema.numero, vista.sala, vista.color)
    return EntradaGrafo(tema, cargado.grafo, textos, primera_diapositiva(cargado.presentacion))


def datos_de_pagina(grafo: GrafoGlobal, ontologia: Ontologia | None = None) -> dict[str, object]:
    """Lo que lee grafo.js: nombres cortos para que el HTML pese poco."""
    return {
        "temas": {
            t.id: {"titulo": t.titulo, "pieza": t.pieza, "sala": t.sala, "color": t.color}
            for t in grafo.temas.values()
        },
        "nodos": {
            n.id: {"nombre": n.nombre, "tipo": nombre_de_clase(n, ontologia), "temas": n.temas, "qid": n.qid}
            for n in grafo.nodos.values()
        },
        "aristas": [
            {"o": a.origen, "d": a.destino, "tipo": nombre_de_relacion(a.tipo, ontologia), "tema": a.tema_id,
             "frase": a.frase, "diapositiva": a.diapositiva}
            for a in grafo.aristas
        ],
    }


def radio_de_nodo(nodo: NodoGrafo, grado: int) -> float:
    return round(min(9.0 + 1.5 * grado + 5.0 * (len(nodo.temas) - 1), 26.0), 1)


def construir_pagina_grafo(
    vistas: Sequence[VistaTema], temas: Sequence[TemaCargado], entorno: Environment,
    carpeta_sitio: Path, ontologia: Ontologia | None = None,
) -> GrafoGlobal:
    por_id = {t.id: t for t in temas}
    entradas = [
        entrada
        for vista in sorted(vistas, key=lambda v: (v.tema.fecha, v.id))
        if (entrada := entrada_de_tema(vista, por_id[vista.id])) is not None
    ]
    grafo = unir_grafos(entradas)
    colocar(grafo)
    grado: dict[str, int] = defaultdict(int)
    for arista in grafo.aristas:
        grado[arista.origen] += 1
        grado[arista.destino] += 1
    salas = sorted({t.sala for t in grafo.temas.values()})
    html = entorno.get_template("grafo.html").render(
        raiz="../",
        grafo=grafo,
        nodos=sorted(grafo.nodos.values(), key=lambda n: (-grado[n.id], n.nombre)),
        grado=grado,
        radio=radio_de_nodo,
        salas=salas,
        ancho=ANCHO_LIENZO,
        alto=ALTO_LIENZO,
        datos=json_para_html(datos_de_pagina(grafo, ontologia)),
        por_nombre=sorted(grafo.nodos.values(), key=lambda n: n.nombre.casefold()),
        n_puentes=sum(n.es_puente for n in grafo.nodos.values()),
        nombre_clase=lambda nodo: nombre_de_clase(nodo, ontologia),
        pocas=len(grafo.nodos) < MUCHAS_ENTIDADES,
    )
    destino = carpeta_sitio / "grafo"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "index.html").write_text(html, encoding="utf-8")
    return grafo
