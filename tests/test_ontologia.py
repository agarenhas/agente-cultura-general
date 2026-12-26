"""Ontología: reglas con las que crece (V18), su uso en los grafos (V16) y la exportación."""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

import fabrica
import pytest
from rdflib import Graph, URIRef

from cultura.construir.rdf import grafo_completo, grafo_ontologia
from cultura.datos import cargar_temas
from cultura.informes import crear_bd
from cultura.modelos import Grafo, Ontologia, Verificacion
from cultura.validacion import v16_grafo, v18_ontologia

BASE: dict[str, Any] = json.loads(fabrica.ONTOLOGIA_BASE.read_text("utf-8"))
URL = "https://x.invalid/cultura/"


def ontologia(cambiar: Any = None) -> Ontologia:
    datos = copy.deepcopy(BASE)
    if cambiar:
        cambiar(datos)
    return Ontologia.model_validate(datos)


def relacion(id_: str, wikidata: str | None, alta: str = fabrica.TEMA_ID, **otros: Any) -> dict[str, Any]:
    return {"id": id_, "etiqueta": otros.get("etiqueta", id_.replace("_", " ")),
            "dominio": otros.get("dominio", ["obra"]), "rango": otros.get("rango", ["lugar"]),
            "wikidata": wikidata, "descripcion": "x", "alta": alta}


@pytest.fixture
def temas(tmp_path: Path) -> Any:
    def con_grafo(grafo: dict[str, Any]) -> Any:
        fabrica.escribir_tema(tmp_path, hasta="preguntas", grafo=grafo)
        return cargar_temas(tmp_path)
    return con_grafo


def test_la_base_cumple_las_reglas(temas: Any) -> None:
    assert v18_ontologia(ontologia(), temas(fabrica.grafo())) == []


def test_una_relacion_nueva_entra_con_su_tema_y_su_par_de_wikidata(temas: Any) -> None:
    grafo = fabrica.grafo()
    grafo["relaciones"].append({"origen": "E02", "tipo": "patrimonio_en", "destino": "E01", "afirmacion": "A01"})
    nueva = relacion("patrimonio_en", "P1435")
    assert v18_ontologia(ontologia(lambda d: d["relaciones"].append(nueva)), temas(grafo)) == []

    sin_usar = relacion("otra_cosa", "P9999")
    fallos = v18_ontologia(ontologia(lambda d: d["relaciones"].append(sin_usar)), temas(fabrica.grafo()))
    assert fallos == [f"relación otra_cosa: el tema {fabrica.TEMA_ID} no la usa"]


@pytest.mark.parametrize(
    ("nueva", "mensaje"),
    [
        (relacion("ubicado_en", "P276"), "mismo equivalente en Wikidata"),
        (relacion("situada_en", "P9001"), "casi la misma"),
        (relacion("esta_en", "P9002", etiqueta="Está en"), "misma etiqueta"),
        (relacion("sin_par", None), "necesita su propiedad de Wikidata"),
        (relacion("rara", "P9003", rango=["planeta"]), "la clase planeta no existe"),
        (relacion("vieja", "P9004", alta="2020-01-01-no-existe"), "no existe"),
    ],
)
def test_reglas_para_crecer(nueva: dict[str, Any], mensaje: str, temas: Any) -> None:
    grafo = fabrica.grafo()
    grafo["relaciones"].append({"origen": "E02", "tipo": nueva["id"], "destino": "E01", "afirmacion": "A01"})
    fallos = v18_ontologia(ontologia(lambda d: d["relaciones"].append(nueva)), temas(grafo))
    assert any(mensaje in f for f in fallos), fallos


def test_clases_nuevas_cuelgan_de_un_tipo(temas: Any) -> None:
    acueducto = {"id": "acueducto", "etiqueta": "Acueducto", "padre": "obra", "wikidata": "Q474",
                 "descripcion": "x", "alta": fabrica.TEMA_ID}
    grafo = fabrica.grafo()
    grafo["entidades"][1]["clase"] = "acueducto"
    assert v18_ontologia(ontologia(lambda d: d["clases"].append(acueducto)), temas(grafo)) == []

    huerfana = {**acueducto, "padre": None}
    assert any("solo los tipos" in f for f in v18_ontologia(ontologia(lambda d: d["clases"].append(huerfana)), temas(grafo)))
    ciclo = [{**acueducto, "padre": "b"}, {**acueducto, "id": "b", "padre": "acueducto", "wikidata": "Q1"}]
    assert any("ciclo" in f for f in v18_ontologia(ontologia(lambda d: d["clases"].extend(ciclo)), temas(grafo)))


def test_v16_dominio_rango_y_clase() -> None:
    verificacion = Verificacion.model_validate(fabrica.verificacion())
    datos = fabrica.grafo()
    datos["relaciones"] = [{"origen": "E01", "tipo": "sede_en", "destino": "E02", "afirmacion": "A01"}]
    fallos = v16_grafo(Grafo.model_validate(datos), verificacion, [], ontologia())
    assert len(fallos) == 2  # Segovia no es una organización ni el acueducto un lugar
    datos = fabrica.grafo()
    datos["entidades"][0]["clase"] = "ciudad"
    assert v16_grafo(Grafo.model_validate(datos), verificacion, [], ontologia()) == []
    datos["entidades"][0]["clase"] = "batalla"
    fallos = v16_grafo(Grafo.model_validate(datos), verificacion, [], ontologia())
    assert "E01: la clase batalla no es un tipo de lugar" in fallos


def test_rdf_con_procedencia_y_consulta_a_un_salto(temas: Any) -> None:
    cargados = temas(fabrica.grafo())
    rdf = grafo_completo(ontologia(), cargados, URL)
    vuelta = Graph().parse(data=rdf.serialize(format="turtle"), format="turtle")
    assert len(vuelta) == len(rdf)
    assert (URIRef("http://www.wikidata.org/entity/Q200"), URIRef(URL + "ontologia#situado_en"),
            URIRef("http://www.wikidata.org/entity/Q100")) in vuelta
    # Lo que hará el RAG: vecinos de una entidad, con la afirmación y las fuentes que lo dicen.
    filas = list(vuelta.query("""
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX prov: <http://www.w3.org/ns/prov#>
        PREFIX schema: <https://schema.org/>
        PREFIX dcterms: <http://purl.org/dc/terms/>
        SELECT ?vecino ?texto ?fuente WHERE {
          ?e rdf:object <http://www.wikidata.org/entity/Q100> ; rdf:subject ?vecino ;
             prov:wasDerivedFrom ?a .
          ?a schema:text ?texto ; dcterms:source ?fuente .
        }"""))
    assert {str(f[0]) for f in filas} == {"http://www.wikidata.org/entity/Q200"}
    assert all(str(f[2]).startswith("http") for f in filas) and filas


def test_ontologia_ttl_tiene_clases_y_propiedades() -> None:
    rdf = grafo_ontologia(ontologia(), URL)
    clases = set(rdf.subjects(URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"),
                              URIRef("http://www.w3.org/2002/07/owl#Class")))
    assert URIRef(URL + "ontologia#ciudad") in clases
    assert len(clases) == len(BASE["clases"]) + 2  # más Tema y Afirmacion


def test_bd_con_entidades_y_ontologia(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    ruta = tmp_path / "cultura.db"
    crear_bd(ruta, tmp_path, cargar_temas(tmp_path))
    conexion = sqlite3.connect(ruta)
    filas = conexion.execute(
        "SELECT o.nombre, t.etiqueta, d.nombre FROM relaciones r "
        "JOIN entidades o ON o.id = r.origen_id JOIN entidades d ON d.id = r.destino_id "
        "JOIN tipos_relacion t ON t.id = r.tipo"
    ).fetchall()
    assert filas == [("Acueducto", "está en", "Segovia")]
    assert conexion.execute("SELECT padre FROM clases WHERE id = 'ciudad'").fetchone() == ("lugar",)
