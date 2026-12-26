"""Página de cada test y su clave para corregir en el servidor (secciones 10 y 15)."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment
from markupsafe import Markup

from cultura.config import NOMBRES_SALA, Config
from cultura.datos import TemaCargado
from cultura.modelos import Clave, Pregunta, PreguntaClave, Tema, TestPublicado


@dataclass(frozen=True)
class PreguntaDelTest:
    pregunta: Pregunta
    tema: Tema


def numero_de_semana(test_id: str) -> int:
    return int(test_id.split("-S")[1])


def titulo_test(test: TestPublicado) -> str:
    return f"Test de la semana {numero_de_semana(test.id)}"


def orden_de_opciones(pregunta: Pregunta, semilla: int) -> list[int]:
    """Orden en que se enseñan las opciones: `orden[i]` es el índice original de la i-ésima.

    Lo decide la semilla del test, así que cada construcción da el mismo orden.
    """
    orden = list(range(len(pregunta.opciones)))
    random.Random(f"{semilla}:{pregunta.id}").shuffle(orden)
    return orden


def preguntas_del_test(
    test: TestPublicado, temas: list[TemaCargado]
) -> list[PreguntaDelTest]:
    """Las preguntas del test en su orden, sin las retiradas después de publicarlo."""
    por_id: dict[str, PreguntaDelTest] = {}
    for cargado in temas:
        if cargado.tema is None or cargado.preguntas is None:
            continue
        for pregunta in cargado.preguntas.preguntas:
            por_id[pregunta.id] = PreguntaDelTest(pregunta, cargado.tema)
    elegidas = [por_id[p] for p in test.preguntas if p in por_id]
    return [e for e in elegidas if not e.pregunta.retirada]


def crear_clave(test: TestPublicado, preguntas: list[PreguntaDelTest]) -> Clave:
    return Clave(
        id=test.id,
        fecha=test.fecha,
        preguntas=[
            PreguntaClave(
                id=e.pregunta.id,
                correcta=e.pregunta.correcta,
                tema_id=e.tema.id,
                categoria=e.tema.categoria,
                ambito=e.tema.ambito,
                dificultad=e.pregunta.dificultad,
                edad_dias=(test.fecha - e.tema.fecha).days,
            )
            for e in preguntas
        ],
    )


def datos_pagina(
    test: TestPublicado, preguntas: list[PreguntaDelTest], config: Config
) -> dict[str, object]:
    """Lo que la página necesita. `orden` traduce lo que se ve al orden original."""
    colores = config.diseno.colores.salas
    lista = []
    for e in preguntas:
        orden = orden_de_opciones(e.pregunta, test.semilla)
        lista.append({
            "id": e.pregunta.id,
            "enunciado": e.pregunta.enunciado,
            "opciones": [e.pregunta.opciones[i] for i in orden],
            "orden": orden,
            "correcta": orden.index(e.pregunta.correcta),
            "explicacion": e.pregunta.explicacion,
            "sala": NOMBRES_SALA[e.tema.categoria],
            "color": colores[e.tema.categoria],
            "tema": e.tema.titulo,
            "enlace": f"../../temas/{e.tema.id}/#/{e.pregunta.diapositiva}",
        })
    return {
        "id": test.id,
        "titulo": titulo_test(test),
        "fecha": test.fecha.isoformat(),
        "url_envio": config.sistema.resultados.url_envio,
        "preguntas": lista,
    }


def json_para_html(datos: object) -> Markup:
    """JSON que se puede meter en un <script> sin que un texto lo cierre."""
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    return Markup(texto.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def minutos_aproximados(n_preguntas: int) -> int:
    return max(1, round(n_preguntas * 25 / 60))


def construir_test(
    test: TestPublicado, temas: list[TemaCargado], config: Config, entorno: Environment,
    carpeta_sitio: Path,
) -> Path | None:
    preguntas = preguntas_del_test(test, temas)
    if not preguntas:
        print(f"El test {test.id} no tiene preguntas publicables: no se construye")
        return None
    destino = carpeta_sitio / "tests" / test.id
    destino.mkdir(parents=True, exist_ok=True)
    datos = datos_pagina(test, preguntas, config)
    html = entorno.get_template("test.html").render(
        raiz="../../",
        titulo=datos["titulo"],
        n=len(preguntas),
        minutos=minutos_aproximados(len(preguntas)),
        datos=json_para_html(datos),
    )
    (destino / "index.html").write_text(html, encoding="utf-8")
    clave = crear_clave(test, preguntas)
    (destino / "clave.json").write_text(
        clave.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    return destino
