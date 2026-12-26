"""Pruebas de las órdenes que leen y escriben `datos/`."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import fabrica
import pytest

from cultura import red
from cultura.cli import main
from cultura.config import NOMBRES_AMBITO, NOMBRES_SALA, cargar_config
from cultura.datos import cargar_temas, crear_slug, leer_catalogo, leer_tests
from cultura.informes import buscar_conexiones, crear_bd, muestra_auditoria, tamano_objetivo_celda
from cultura.sorteos import construir_banco, generar_test, id_semana, sortear_dia

CONFIG = cargar_config()
CABECERA = "id,titulo,pregunta,ambito,categoria,qid,sitelinks,origen,estado,motivo\n"


def escribir_catalogo(carpeta: Path, por_celda: int = 2) -> None:
    filas = [
        f"{a}-{c}-{i:03d},Título {a} {c} {i},¿Pregunta?,{a},{c},Q{n},5,prueba,pendiente,\n"
        for n, (a, c, i) in enumerate(
            (a, c, i)
            for a in CONFIG.sistema.temas.ambitos
            for c in CONFIG.sistema.temas.categorias
            for i in range(por_celda)
        )
    ]
    (carpeta / "catalogo.csv").write_text(CABECERA + "".join(filas), "utf-8")


def test_nombres_para_cada_sala_y_ambito() -> None:
    assert set(NOMBRES_SALA) == set(CONFIG.sistema.temas.categorias)
    assert set(NOMBRES_AMBITO) == set(CONFIG.sistema.temas.ambitos)


def test_slug_sin_tildes_y_con_guiones() -> None:
    assert crear_slug("La expulsión de los moriscos (1609)") == "la-expulsion-de-los-moriscos-1609"
    assert len(crear_slug("palabra " * 30)) <= 60


def test_semana_iso() -> None:
    assert id_semana(date(2026, 12, 27)) == "2026-S52"
    assert id_semana(date(2027, 1, 3)) == "2026-S53"


def test_sortear_crea_tema_marca_catalogo_y_no_repite(tmp_path: Path) -> None:
    escribir_catalogo(tmp_path)
    primero = sortear_dia(tmp_path, CONFIG, date(2027, 1, 1))
    assert primero.nuevo
    tema = primero.tema
    assert tema.numero == 1 and tema.id.startswith("2027-01-01-")
    assert (tmp_path / "temas" / tema.id / "tema.json").exists()
    estados = {f.id: f.estado for f in leer_catalogo(tmp_path / "catalogo.csv")}
    assert estados[tema.catalogo_id] == "publicado"
    assert list(estados.values()).count("publicado") == 1
    otra_vez = sortear_dia(tmp_path, CONFIG, date(2027, 1, 1))
    assert not otra_vez.nuevo and otra_vez.tema == tema
    segundo = sortear_dia(tmp_path, CONFIG, date(2027, 1, 2))
    assert segundo.tema.numero == 2
    assert segundo.tema.categoria != tema.categoria  # descanso de categoría


def test_sortear_sin_catalogo_da_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no quedan temas"):
        sortear_dia(tmp_path, CONFIG, date(2027, 1, 1))


def test_banco_cuenta_veces_y_descanso(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    temas = cargar_temas(tmp_path)
    tests = [
        fabrica_test("2026-S52", "2026-12-27", ["2026-12-22-P1", "2026-12-22-P2"]),
        fabrica_test("2027-S01", "2027-01-10", ["2026-12-22-P1"]),
    ]
    banco = {p.id: p for p in construir_banco(temas, tests, date(2027, 1, 17))}
    assert (banco["2026-12-22-P1"].veces, banco["2026-12-22-P1"].tests_desde_ultima) == (2, 1)
    assert (banco["2026-12-22-P2"].veces, banco["2026-12-22-P2"].tests_desde_ultima) == (1, 2)
    assert banco["2026-12-22-P3"].tests_desde_ultima is None


def fabrica_test(test_id: str, fecha: str, preguntas: list[str]):  # type: ignore[no-untyped-def]
    from cultura.modelos import TestPublicado

    return TestPublicado.model_validate(
        {"id": test_id, "fecha": fecha, "semilla": 1, "preguntas": preguntas}
    )


def test_generar_test_y_no_repetir(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    resultado = generar_test(tmp_path, CONFIG, date(2026, 12, 27))
    assert resultado.nuevo and resultado.test.id == "2026-S52"
    assert len(resultado.test.preguntas) == 6  # el banco solo tiene un tema
    assert not generar_test(tmp_path, CONFIG, date(2026, 12, 27)).nuevo
    assert len(leer_tests(tmp_path)) == 1


def test_el_test_no_usa_preguntas_retiradas(tmp_path: Path) -> None:
    datos = fabrica.preguntas()
    datos["preguntas"][0]["retirada"] = True
    fabrica.escribir_tema(tmp_path, preguntas=datos)
    test = generar_test(tmp_path, CONFIG, date(2026, 12, 27)).test
    assert "2026-12-22-P1" not in test.preguntas


def test_comprobar_red_con_y_sin_www() -> None:
    respuestas = {
        "https://bueno.es/": ("accesible", "HTTP 200"),
        "https://solo-www.es/": ("bloqueado", "Tunnel connection failed"),
        "https://www.solo-www.es/": ("accesible", "HTTP 301"),
        "https://malo.es/": ("bloqueado", "Tunnel connection failed"),
        "https://www.malo.es/": ("bloqueado", "Tunnel connection failed"),
    }

    def probar(url: str) -> tuple[red.Estado, str]:
        estado, detalle = respuestas.get(url, ("error", "?"))
        return estado, detalle  # type: ignore[return-value]

    pruebas = {
        p.dominio: p.estado for p in red.comprobar(["bueno.es", "solo-www.es", "malo.es"], probar)
    }
    assert pruebas == {"bueno.es": "accesible", "solo-www.es": "accesible", "malo.es": "bloqueado"}


def test_muestra_de_red_incluye_wikimedia() -> None:
    muestra = red.dominios_a_probar(CONFIG.fuentes, todos=False)
    assert {"wikipedia.org", "wikimedia.org"} <= set(muestra)
    assert len(red.dominios_a_probar(CONFIG.fuentes, todos=True)) > len(muestra)


def test_conexiones_por_qid(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    fabrica.escribir_tema(tmp_path, "2026-12-23-otro-tema")
    temas = cargar_temas(tmp_path)
    coincidencias = buscar_conexiones(temas[1], temas)
    assert [c.tema_id for c in coincidencias] == [fabrica.TEMA_ID]
    assert len(coincidencias[0].entidades) == 2
    assert buscar_conexiones(temas[0], temas) == []


def test_tamano_de_celda() -> None:
    assert tamano_objetivo_celda(0.35, 0.18) == 15
    assert tamano_objetivo_celda(0.06, 0.06) == 3


def test_auditoria_reproducible_y_desde_la_ultima(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    temas = cargar_temas(tmp_path)
    semilla, muestra = muestra_auditoria(tmp_path, temas, 5, date(2027, 1, 30))
    assert len(muestra) == 5 and len({a.id for a in muestra}) == 5
    assert muestra_auditoria(tmp_path, temas, 5, date(2027, 1, 30)) == (semilla, muestra)
    (tmp_path / "auditorias.jsonl").write_text(
        json.dumps({"fecha": "2026-12-30", "tema": "x", "id": "A01", "veredicto": "correcta"})
        + "\n",
        "utf-8",
    )
    assert muestra_auditoria(tmp_path, temas, 5, date(2027, 1, 30))[1] == []


def test_bd(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    ruta = tmp_path / "cultura.db"
    crear_bd(ruta, tmp_path, cargar_temas(tmp_path))
    with sqlite3.connect(ruta) as conexion:
        assert conexion.execute("SELECT count(*) FROM afirmaciones").fetchone() == (12,)
        assert conexion.execute("SELECT count(*) FROM fuentes").fetchone() == (24,)
        assert conexion.execute("SELECT count(*) FROM preguntas").fetchone() == (6,)
        assert conexion.execute("SELECT count(*) FROM relaciones").fetchone() == (1,)


def test_cli_validar(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fabrica.escribir_tema(tmp_path, hasta="dosier")
    argumentos = ["--datos", str(tmp_path), "validar", "--tema", fabrica.TEMA_ID]
    assert main([*argumentos, "--hasta", "dosier"]) == 0
    assert main(argumentos) == 1
    assert "falta verificacion.json" in capsys.readouterr().out
