"""Páginas del sitio que no son temas: tests, portada con archivo y novedades.json."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment

from cultura.config import NOMBRES_AMBITO, NOMBRES_SALA, Config
from cultura.construir.grafo_web import construir_pagina_grafo
from cultura.construir.rdf import escribir_rdf
from cultura.construir.tests_web import (
    construir_test,
    crear_clave,
    json_para_html,
    preguntas_del_test,
    titulo_test,
)
from cultura.construir.vista import VistaTema
from cultura.datos import leer_tests, ontologia_o_vacia
from cultura.modelos import (
    Clave,
    Novedades,
    NovedadTema,
    NovedadTest,
    Portada,
    TestPublicado,
)

if TYPE_CHECKING:
    from cultura.construir import Construidos

MAX_NOVEDADES = 14
DIAS_RECIENTES = 7


@dataclass(frozen=True)
class TestConstruido:
    test: TestPublicado
    clave: Clave

    @property
    def titulo(self) -> str:
        return titulo_test(self.test)

    @property
    def n_recientes(self) -> int:
        return sum(1 for p in self.clave.preguntas if p.edad_dias <= DIAS_RECIENTES)


def novedad_de_tema(vista: VistaTema, base_url: str) -> NovedadTema:
    url = f"{base_url}temas/{vista.id}/"
    imagen = vista.portada
    return NovedadTema(
        id=f"tema:{vista.id}",
        tipo="tema",
        fecha=vista.tema.fecha,
        titulo=vista.tema.titulo,
        resumen=vista.resumen,
        sala=vista.sala,
        ambito=vista.ambito,
        pieza=vista.tema.numero,
        color=vista.color,
        url=url,
        pptx=url + vista.nombre_pptx,
        imagen=url + imagen.archivo if imagen else None,
        imagen_alt=imagen.alt if imagen else None,
        imagen_credito=vista.credito(imagen) if imagen else None,
    )


def novedad_de_test(construido: TestConstruido, base_url: str) -> NovedadTest:
    return NovedadTest(
        id=f"test:{construido.test.id}",
        tipo="test",
        fecha=construido.test.fecha,
        titulo=construido.titulo,
        url=f"{base_url}tests/{construido.test.id}/",
        n_preguntas=len(construido.clave.preguntas),
        n_recientes=construido.n_recientes,
    )


def crear_novedades(
    vistas: list[VistaTema], tests: list[TestConstruido], base_url: str
) -> Novedades:
    """Las 14 publicaciones más recientes, de la más nueva a la más antigua."""
    elementos: list[NovedadTema | NovedadTest] = [novedad_de_tema(v, base_url) for v in vistas]
    elementos += [novedad_de_test(t, base_url) for t in tests]
    elementos.sort(key=lambda e: (e.fecha, e.id), reverse=True)
    return Novedades(elementos=elementos[:MAX_NOVEDADES])


def ficha_de_archivo(vista: VistaTema) -> dict[str, object]:
    """Lo que la portada necesita de cada tema para enseñarlo, filtrarlo y buscarlo."""
    imagen = vista.portada
    portada = vista.diapositivas[0]
    titulares = [d.titulo for d in vista.diapositivas[1:]]
    return {
        "id": vista.id,
        "titulo": vista.tema.titulo,
        "pregunta": vista.tema.pregunta,
        "gancho": portada.gancho if isinstance(portada, Portada) else "",
        "fecha": vista.tema.fecha.isoformat(),
        "pieza": vista.tema.numero,
        "sala": vista.tema.categoria,
        "ambito": vista.tema.ambito,
        "nombre_sala": vista.sala,
        "nombre_ambito": vista.ambito,
        "color": vista.color,
        "url": f"temas/{vista.id}/",
        "miniatura": f"temas/{vista.id}/{imagen.archivo}" if imagen else "",
        "texto": " ".join([*vista.resumen, *titulares]),
    }


def construir_portada(
    vistas: list[VistaTema], tests: list[TestConstruido], entorno: Environment,
    carpeta_sitio: Path,
) -> None:
    recientes = sorted(vistas, key=lambda v: (v.tema.fecha, v.id), reverse=True)
    fichas = [ficha_de_archivo(v) for v in recientes]
    salas = sorted({v.tema.categoria for v in vistas}, key=lambda c: NOMBRES_SALA[c])
    ambitos = [a for a in NOMBRES_AMBITO if any(v.tema.ambito == a for v in vistas)]
    html = entorno.get_template("portada.html").render(
        raiz="",
        hoy=recientes[0] if recientes else None,
        ultimo_test=max(tests, key=lambda t: t.test.fecha) if tests else None,
        tests=sorted(tests, key=lambda t: t.test.fecha, reverse=True),
        fichas=fichas,
        salas=[(c, NOMBRES_SALA[c]) for c in salas],
        ambitos=[(a, NOMBRES_AMBITO[a]) for a in ambitos],
        datos=json_para_html(fichas),
    )
    (carpeta_sitio / "index.html").write_text(html, encoding="utf-8")


def construir_paginas(
    construidos: Construidos, config: Config, carpeta_datos: Path, carpeta_sitio: Path,
    base_url: str, entorno: Environment,
) -> int:
    tests: list[TestConstruido] = []
    for test in leer_tests(carpeta_datos):
        if construir_test(test, construidos.temas, config, entorno, carpeta_sitio):
            clave = crear_clave(test, preguntas_del_test(test, construidos.temas))
            tests.append(TestConstruido(test, clave))
            print(f"Construido el test {test.id}")
    construir_portada(construidos.vistas, tests, entorno, carpeta_sitio)
    ontologia = ontologia_o_vacia(carpeta_datos)
    construir_pagina_grafo(
        construidos.vistas, construidos.temas, entorno, carpeta_sitio, ontologia
    )
    publicados = {v.id for v in construidos.vistas}
    escribir_rdf(
        ontologia, [t for t in construidos.temas if t.id in publicados], base_url, carpeta_sitio
    )
    novedades = crear_novedades(construidos.vistas, tests, base_url)
    (carpeta_sitio / "novedades.json").write_text(
        novedades.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    (carpeta_sitio / ".nojekyll").write_text("", encoding="utf-8")
    return 0
