"""Página del grafo: unión de los grafos de cada tema y su disposición en el lienzo."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
import pytest

from cultura.construir.grafo_web import (
    EntradaGrafo,
    TemaEnGrafo,
    colocar,
    disposicion_fuerzas,
    separar,
    unir_grafos,
)
from cultura.modelos import Grafo


def grafo(tema_id: str, entidades: list[tuple[str, str | None, str]], relaciones: list[tuple[str, str, str]]) -> Grafo:
    return Grafo.model_validate({
        "tema_id": tema_id,
        "entidades": [{"clave": c, "qid": q, "nombre": n, "tipo": "lugar"} for c, q, n in entidades],
        "relaciones": [{"origen": o, "tipo": "en", "destino": d, "afirmacion": a} for o, d, a in relaciones],
    })


def entrada(tema_id: str, g: Grafo, textos: dict[str, str]) -> EntradaGrafo:
    return EntradaGrafo(TemaEnGrafo(tema_id, tema_id, 1, "Historia", "#123456"), g, textos, {"A01": 4})


def test_la_misma_entidad_se_une_por_qid_y_sin_qid_no() -> None:
    uno = grafo("t1", [("E01", "Q71", "Ginebra"), ("E02", None, "Muralla")], [("E02", "E01", "A01")])
    dos = grafo("t2", [("E01", "Q71", "Ginebra"), ("E02", None, "Muralla")], [("E01", "E02", "A01")])
    unido = unir_grafos([entrada("t1", uno, {"A01": "La muralla de Ginebra."}),
                         entrada("t2", dos, {"A01": "Ginebra y su muralla."})])
    assert unido.nodos["Q71"].temas == ["t1", "t2"]
    assert unido.nodos["Q71"].es_puente
    assert {"t1/E02", "t2/E02"} <= set(unido.nodos)
    assert len(unido.aristas) == 2
    assert unido.aristas[0].frase == "La muralla de Ginebra."
    assert unido.aristas[0].diapositiva == 4


def test_sin_afirmacion_publicada_no_hay_relacion_y_no_se_repiten() -> None:
    g = grafo("t1", [("E01", "Q1", "A"), ("E02", "Q2", "B")],
              [("E01", "E02", "A01"), ("E01", "E02", "A01"), ("E02", "E01", "A09")])
    unido = unir_grafos([entrada("t1", g, {"A01": "A está en B."})])
    assert len(unido.aristas) == 1  # la repetida se queda una vez y la de A09 no está publicada


def test_disposicion_determinista_finita_y_dentro_del_radio() -> None:
    enlaces = [(0, 1, 1.0), (1, 2, 1.0), (2, 0, 1.0), (3, 4, 1.0)]
    a = disposicion_fuerzas(6, enlaces, 7)
    b = disposicion_fuerzas(6, enlaces, 7)
    assert np.array_equal(a, b)
    assert np.isfinite(a).all()
    assert np.linalg.norm(a, axis=1).max() == pytest.approx(1.0)
    assert a.shape == (6, 3)
    assert disposicion_fuerzas(1, [], 7).tolist() == [[0.0, 0.0, 0.0]]
    assert disposicion_fuerzas(0, [], 7, dimensiones=2).shape == (0, 2)


def test_separar_aparta_los_puntos_pegados() -> None:
    puntos = separar(np.array([[0.0, 0.0], [0.01, 0.0], [0.5, 0.5]]), 0.3)
    assert np.linalg.norm(puntos[0] - puntos[1]) >= 0.29
    assert np.linalg.norm(puntos, axis=1).max() <= 1.0 + 1e-9


def test_colocar_deja_todo_dentro_del_lienzo() -> None:
    entradas = []
    for t in range(6):
        entidades = [(f"E{i:02d}", f"Q{t * 100 + i}", f"Cosa {t}-{i}") for i in range(1, 12)]
        entidades.append(("E99", "Q1", "Compartida"))
        relaciones = [(f"E{i:02d}", f"E{i + 1:02d}", "A01") for i in range(1, 11)]
        entradas.append(entrada(f"t{t}", grafo(f"t{t}", entidades, relaciones), {"A01": "x"}))
    unido = unir_grafos(entradas)
    colocar(unido)
    for nodo in unido.nodos.values():
        if len(nodo.temas) == 1:  # dentro de la esfera de su tema
            tema = unido.temas[nodo.temas[0]]
            distancia = np.linalg.norm([nodo.x - tema.x, nodo.y - tema.y, nodo.z - tema.z])
            assert distancia <= unido.radio_halo
    assert unido.radio_halo > 0
    assert any(abs(n.z) > 1 for n in unido.nodos.values())  # de verdad en 3D
    assert len(unido.nodos["Q1"].temas) == 6


def _distancia_minima_entre_temas(unido: object) -> float:
    # Los centros están en un plano (z = 0): de frente, tampoco se pisan al proyectarse.
    centros = np.array([[t.x, t.y, t.z] for t in unido.temas.values()])  # type: ignore[attr-defined]
    assert np.allclose(centros[:, 2], 0.0)
    distancias = np.linalg.norm(centros[:, None] - centros[None, :], axis=-1)
    np.fill_diagonal(distancias, np.inf)
    return float(distancias.min())


def test_los_temas_no_se_pisan_aunque_compartan_una_entidad() -> None:
    """Caso real: Ginebra y Procter & Gamble solo comparten «España» y salían superpuestos."""
    entradas = []
    for t, comparte in ((0, True), (1, False), (2, True)):
        entidades = [(f"E{i:02d}", f"Q{t * 100 + i}", f"Cosa {t}-{i}") for i in range(1, 16)]
        if comparte:
            entidades.append(("E99", "Q29", "España"))
        relaciones = [(f"E{i:02d}", f"E{i + 1:02d}", "A01") for i in range(1, 15)]
        entradas.append(entrada(f"t{t}", grafo(f"t{t}", entidades, relaciones), {"A01": "x"}))
    unido = unir_grafos(entradas)
    colocar(unido)
    # Dos esferas de radio radio_halo no se tocan.
    assert _distancia_minima_entre_temas(unido) > 2 * unido.radio_halo


def test_escala_a_muchos_temas() -> None:
    """Tres años de temas diarios caben en unos segundos."""
    entradas = []
    for t in range(1100):
        entidades = [(f"E{i:02d}", f"Q{t * 100 + i}", f"Cosa {i}") for i in range(1, 21)]
        entidades.append(("E99", f"Q9{t % 40}", "Compartida"))
        relaciones = [(f"E{i:02d}", f"E{i + 1:02d}", "A01") for i in range(1, 20)]
        entradas.append(entrada(f"t{t:04d}", grafo(f"t{t:04d}", entidades, relaciones), {"A01": "x"}))
    unido = unir_grafos(entradas)
    inicio = time.perf_counter()
    colocar(unido)
    assert time.perf_counter() - inicio < 120
    assert _distancia_minima_entre_temas(unido) > 2 * unido.radio_halo * 0.98
    assert all(np.isfinite([n.x, n.y, n.z]).all() for n in unido.nodos.values())


def test_la_pagina_se_construye_con_sus_datos(tmp_path: Path) -> None:
    from cultura.config import RAIZ, cargar_config
    from cultura.construir import construir_sitio

    if not (RAIZ / "node_modules" / "reveal.js").exists():
        pytest.skip("falta node_modules: ejecuta npm ci")
    sitio = tmp_path / "sitio"
    codigo = construir_sitio(cargar_config(), RAIZ / "ejemplos" / "demo", sitio, "https://x.invalid/", None, False)
    assert codigo == 0
    html = (sitio / "grafo" / "index.html").read_text("utf-8")
    incrustado = re.search(r'<script type="application/json" id="datos-grafo">(.*?)</script>', html, re.DOTALL)
    assert incrustado is not None
    datos = json.loads(incrustado.group(1))
    assert len(datos["temas"]) == 2
    assert any(len(n["temas"]) == 2 for n in datos["nodos"].values())
    assert all(len(n["p"]) == 3 for n in datos["nodos"].values())
    assert 'src="../estaticos/grafo.js"' in html and "importmap" in html
    assert (sitio / "estaticos" / "three" / "three.module.js").exists()
    assert datos["nodos"].keys() == set(re.findall(r'data-elegir="([^"]+)"', html))
    assert 'href="grafo/"' in (sitio / "index.html").read_text("utf-8")
