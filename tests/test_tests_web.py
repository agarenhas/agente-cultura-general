"""Página del test y clave.json (secciones 10 y 15)."""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from cultura.cli import con_url_envio
from cultura.config import RAIZ, cargar_config
from cultura.construir import crear_entorno
from cultura.construir.tests_web import (
    construir_test,
    crear_clave,
    datos_pagina,
    json_para_html,
    orden_de_opciones,
    preguntas_del_test,
    titulo_test,
)
from cultura.datos import cargar_temas
from cultura.modelos import Clave, TestPublicado

DEMO = RAIZ / "ejemplos" / "demo"


def crear_test_demo() -> TestPublicado:
    preguntas = [
        p.id for t in cargar_temas(DEMO) if t.preguntas is not None for p in t.preguntas.preguntas
    ]
    return TestPublicado(id="2026-S52", fecha=date(2026, 12, 27), semilla=123, preguntas=preguntas)


def test_el_orden_de_las_opciones_es_una_permutacion_fija() -> None:
    elegidas = preguntas_del_test(crear_test_demo(), cargar_temas(DEMO))
    pregunta = elegidas[0].pregunta
    orden = orden_de_opciones(pregunta, 123)
    assert sorted(orden) == list(range(len(pregunta.opciones)))
    assert orden_de_opciones(pregunta, 123) == orden
    ordenes = {tuple(orden_de_opciones(e.pregunta, 123)) for e in elegidas}
    assert len(ordenes) > 1  # no siempre en el mismo sitio


def test_la_pagina_traduce_bien_al_orden_original() -> None:
    test = crear_test_demo()
    elegidas = preguntas_del_test(test, cargar_temas(DEMO))
    datos = datos_pagina(test, elegidas, cargar_config())
    lista = datos["preguntas"]
    assert isinstance(lista, list)
    for vista, elegida in zip(lista, elegidas, strict=True):
        original = elegida.pregunta
        assert vista["opciones"][vista["correcta"]] == original.opciones[original.correcta]
        assert vista["orden"][vista["correcta"]] == original.correcta
        for i, texto in enumerate(vista["opciones"]):
            assert original.opciones[vista["orden"][i]] == texto
        assert vista["enlace"] == f"../../temas/{elegida.tema.id}/#/{original.diapositiva}"


def test_la_clave_usa_el_orden_original_y_la_edad() -> None:
    test = crear_test_demo()
    elegidas = preguntas_del_test(test, cargar_temas(DEMO))
    clave = crear_clave(test, elegidas)
    assert [p.id for p in clave.preguntas] == test.preguntas
    primera = clave.preguntas[0]
    assert primera.correcta == elegidas[0].pregunta.correcta
    assert primera.edad_dias == (test.fecha - elegidas[0].tema.fecha).days
    assert primera.categoria == elegidas[0].tema.categoria


def test_las_preguntas_retiradas_no_salen(tmp_path: Path) -> None:
    datos = tmp_path / "datos"
    shutil.copytree(DEMO, datos)
    ruta = datos / "temas" / "2026-12-21-demo-la-tabla-periodica" / "preguntas.json"
    contenido = json.loads(ruta.read_text("utf-8"))
    contenido["preguntas"][0]["retirada"] = True
    retirada = contenido["preguntas"][0]["id"]
    ruta.write_text(json.dumps(contenido, ensure_ascii=False), "utf-8")
    elegidas = preguntas_del_test(crear_test_demo(), cargar_temas(datos))
    assert retirada not in [e.pregunta.id for e in elegidas]


def test_json_para_html_no_cierra_el_script() -> None:
    texto = str(json_para_html({"a": "</script><b>&"}))
    assert "</script>" not in texto
    assert "<" not in texto and "&" not in texto
    assert json.loads(texto) == {"a": "</script><b>&"}


def test_se_construyen_la_pagina_y_la_clave(tmp_path: Path) -> None:
    test = crear_test_demo()
    url_envio = "https://script.google.com/macros/s/prueba/exec"
    config = con_url_envio(cargar_config(), url_envio)
    destino = construir_test(test, cargar_temas(DEMO), config, crear_entorno(), tmp_path)
    assert destino is not None
    clave = Clave.model_validate_json((destino / "clave.json").read_text("utf-8"))
    assert len(clave.preguntas) == len(test.preguntas)
    html = (destino / "index.html").read_text("utf-8")
    assert titulo_test(test) in html
    incrustado = re.search(
        r'<script type="application/json" id="datos-test">(.*?)</script>', html, re.DOTALL
    )
    assert incrustado is not None
    datos = json.loads(incrustado.group(1))
    assert datos["id"] == test.id
    assert datos["url_envio"] == url_envio
    # La página no lleva el código del correo ni nada personal.
    assert "?c=" not in html


def test_aviso_de_envio_literal() -> None:
    plantilla = (RAIZ / "src" / "cultura" / "plantillas" / "test.html").read_text("utf-8")
    assert (
        "Al terminar, tu alias y tus respuestas se envían a quien te ha pasado este test."
        in plantilla
    )


@pytest.mark.parametrize("campo", ["codigo", "id", "test", "alias", "respuestas"])
def test_el_envio_tiene_los_campos_de_la_especificacion(campo: str) -> None:
    script = (RAIZ / "src" / "cultura" / "estaticos" / "test.js").read_text("utf-8")
    cuerpo = script.split("const envio = {", 1)[1].split("};", 1)[0]
    assert re.search(rf"\b{campo}\b", cuerpo)
