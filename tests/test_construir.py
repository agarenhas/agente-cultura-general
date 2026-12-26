"""Generador de presentaciones: de los JSON del tema DEMO a la web y al PPTX."""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from cultura.config import RAIZ, cargar_config
from cultura.construir import construir_sitio
from cultura.construir.diapositivas_pptx import textos_de_pptx
from cultura.construir.mapas import encuadrar, equal_earth, equirrectangular, ruta_svg
from cultura.construir.svg import formatear_numero
from cultura.construir.vista import Referencia, partir_referencias
from cultura.datos import cargar_temas
from cultura.modelos import Presentacion

DEMO = RAIZ / "ejemplos" / "demo"
NODE = RAIZ / "node_modules"

necesita_node = pytest.mark.skipif(
    not (NODE / "reveal.js").exists(), reason="falta node_modules: ejecuta npm ci"
)


def texto_plano(contenido: str) -> str:
    """HTML sin etiquetas y con los espacios normalizados."""
    sin_etiquetas = re.sub(r"<[^>]+>", " ", contenido)
    return " ".join(html.unescape(sin_etiquetas).split())


@pytest.fixture(scope="module")
def sitio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not (NODE / "reveal.js").exists():
        pytest.skip("falta node_modules: ejecuta npm ci")
    datos = tmp_path_factory.mktemp("datos")
    shutil.copytree(DEMO, datos, dirs_exist_ok=True)
    salida = tmp_path_factory.mktemp("sitio")
    codigo = construir_sitio(
        cargar_config(), datos, salida, "https://ejemplo.invalid/cultura/", None, False
    )
    assert codigo == 0
    return salida


def presentaciones() -> list[Presentacion]:
    return [t.presentacion for t in cargar_temas(DEMO) if t.presentacion is not None]


@necesita_node
def test_cada_tema_tiene_web_pptx_y_medios(sitio: Path) -> None:
    for p in presentaciones():
        carpeta = sitio / "temas" / p.tema_id
        assert (carpeta / "index.html").exists()
        assert list(carpeta.glob("*.pptx"))
        for imagen in p.imagenes:
            assert (carpeta / imagen.archivo).exists()
    assert (sitio / "estaticos" / "reveal" / "reveal.js").exists()


@necesita_node
def test_la_web_muestra_todos_los_textos_y_los_creditos(sitio: Path) -> None:
    for p in presentaciones():
        pagina = texto_plano((sitio / "temas" / p.tema_id / "index.html").read_text("utf-8"))
        for diapositiva in p.diapositivas:
            for texto in diapositiva.textos_visibles():
                assert " ".join(texto.split()) in pagina, texto
        for imagen in p.imagenes:
            assert imagen.autor in pagina
            assert imagen.licencia in pagina


@necesita_node
def test_el_pptx_tiene_los_mismos_textos_y_una_diapositiva_mas(sitio: Path) -> None:
    for p in presentaciones():
        pptx = next((sitio / "temas" / p.tema_id).glob("*.pptx"))
        textos = textos_de_pptx(pptx)
        assert len(textos) >= len(p.diapositivas) + 1  # más las referencias
        todo = " ".join(" ".join(t) for t in textos)
        todo = " ".join(todo.split())
        for diapositiva in p.diapositivas:
            for texto in diapositiva.textos_visibles():
                assert " ".join(texto.split()) in todo, texto
        assert "Referencias" in " ".join(textos[-1])


@necesita_node
def test_la_web_no_carga_nada_de_fuera(sitio: Path) -> None:
    for pagina in sitio.rglob("*.html"):
        contenido = pagina.read_text("utf-8")
        for recurso in re.findall(r'(?:src|href)="([^"]+)"', contenido):
            if recurso.startswith("http"):
                # solo enlaces que se abren, nunca recursos que se cargan
                assert not recurso.endswith((".js", ".css", ".woff2")), recurso


def test_un_tema_que_no_valida_no_se_construye(tmp_path: Path) -> None:
    datos = tmp_path / "datos"
    shutil.copytree(DEMO, datos)
    ruta = datos / "temas" / "2026-12-22-demo-marie-curie" / "presentacion.json"
    contenido = json.loads(ruta.read_text("utf-8"))
    contenido["diapositivas"][2]["titulo"] = "Un titular demasiado largo " * 20
    ruta.write_text(json.dumps(contenido, ensure_ascii=False), "utf-8")
    codigo = construir_sitio(cargar_config(), datos, tmp_path / "sitio", "https://x.invalid/", None, False)
    assert codigo == 1
    assert not (tmp_path / "sitio").exists()


def test_un_tema_a_medias_no_se_publica(tmp_path: Path) -> None:
    if not (NODE / "reveal.js").exists():
        pytest.skip("falta node_modules: ejecuta npm ci")
    datos = tmp_path / "datos"
    shutil.copytree(DEMO, datos)
    (datos / "temas" / "2026-12-22-demo-marie-curie" / "preguntas.json").unlink()
    codigo = construir_sitio(cargar_config(), datos, tmp_path / "sitio", "https://x.invalid/", None, False)
    assert codigo == 0
    assert not (tmp_path / "sitio" / "temas" / "2026-12-22-demo-marie-curie").exists()
    assert (tmp_path / "sitio" / "temas" / "2026-12-21-demo-la-tabla-periodica").exists()


def test_formatear_numero_al_estilo_espanol() -> None:
    assert formatear_numero(118) == "118"
    assert formatear_numero(1234567) == "1.234.567"
    assert formatear_numero(3.5) == "3,5"
    assert formatear_numero(12345.75) == "12.345,8"


def test_proyecciones() -> None:
    assert equal_earth(0, 0) == pytest.approx((0.0, 0.0))
    x_este, _ = equal_earth(90, 0)
    x_oeste, _ = equal_earth(-90, 0)
    assert x_este == pytest.approx(-x_oeste)
    _, y_norte = equal_earth(0, 60)
    assert y_norte < 0  # el norte queda arriba en pantalla
    encuadre = encuadrar(equirrectangular(40), (-10.0, 35.0, 5.0, 44.0), 800, 600)
    for lon, lat in ((-10, 35), (5, 44), (-3.7, 40.4)):
        x, y = encuadre(lon, lat)
        assert -0.01 <= x <= 800.01
        assert -0.01 <= y <= 600.01


def test_ruta_svg_cierra_cada_anillo() -> None:
    ruta = ruta_svg([[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]])
    assert ruta.startswith("M")
    assert ruta.rstrip().endswith("Z")


# Fase 4: portada, novedades.json y V17 sobre el sitio construido ----------------


@necesita_node
def test_el_sitio_construido_pasa_v17(sitio: Path, tmp_path: Path) -> None:
    from cultura.validacion import validar_sitio

    assert validar_sitio(sitio, DEMO, "https://ejemplo.invalid/cultura/") == []


@necesita_node
def test_novedades_absolutas_y_de_la_mas_nueva_a_la_mas_antigua(sitio: Path) -> None:
    from cultura.modelos import Novedades

    novedades = Novedades.model_validate_json((sitio / "novedades.json").read_bytes())
    fechas = [e.fecha for e in novedades.elementos]
    assert fechas == sorted(fechas, reverse=True)
    assert {e.tipo for e in novedades.elementos} == {"tema", "test"}
    for elemento in novedades.elementos:
        assert elemento.url.startswith("https://ejemplo.invalid/cultura/")


@necesita_node
def test_la_portada_usa_rutas_relativas_y_ensena_el_ultimo_tema(sitio: Path) -> None:
    portada = (sitio / "index.html").read_text("utf-8")
    assert 'href="temas/2026-12-22-demo-marie-curie/"' in portada
    assert "ejemplo.invalid" not in portada
    assert 'id="titulo-hoy">DEMO · Marie Curie<' in portada
    assert 'href="tests/2026-S52/"' in portada


def test_las_novedades_se_quedan_en_catorce() -> None:
    from datetime import date, timedelta

    from cultura.construir.paginas import MAX_NOVEDADES, TestConstruido, crear_novedades
    from cultura.modelos import Clave, TestPublicado

    tests = []
    for semana in range(1, 21):
        fecha = date(2026, 1, 4) + timedelta(weeks=semana - 1)
        test = TestPublicado(
            id=f"2026-S{semana:02d}", fecha=fecha, semilla=semana, preguntas=["2026-01-01-P1"]
        )
        clave = Clave.model_validate({
            "id": test.id, "fecha": fecha.isoformat(),
            "preguntas": [{"id": "2026-01-01-P1", "correcta": 0, "tema_id": "x",
                           "categoria": "historia", "ambito": "espana", "dificultad": "media",
                           "edad_dias": 9}],
        })
        tests.append(TestConstruido(test, clave))
    novedades = crear_novedades([], tests, "https://ejemplo.invalid/")
    assert len(novedades.elementos) == MAX_NOVEDADES
    assert novedades.elementos[0].id == "test:2026-S20"
    primero = novedades.elementos[0]
    assert primero.tipo == "test" and primero.n_recientes == 0


def test_sin_temas_se_construye_una_portada_vacia(tmp_path: Path) -> None:
    if not (NODE / "reveal.js").exists():
        pytest.skip("falta node_modules: ejecuta npm ci")
    (tmp_path / "datos").mkdir()
    codigo = construir_sitio(
        cargar_config(), tmp_path / "datos", tmp_path / "sitio", "https://x.invalid/", None, False
    )
    assert codigo == 0
    assert "Todavía no hay temas" in (tmp_path / "sitio" / "index.html").read_text("utf-8")
    assert json.loads((tmp_path / "sitio" / "novedades.json").read_text("utf-8")) == {
        "elementos": []
    }


def test_partir_referencias_en_trozos() -> None:
    refs = [Referencia(f"E{i}", f"T{i}", f"https://ejemplo.org/{i}", date(2026, 1, 1)) for i in range(45)]
    trozos = partir_referencias(refs, 22)
    assert [len(t) for t in trozos] == [22, 22, 1]
    assert [r for t in trozos for r in t] == refs
    assert partir_referencias([], 22) == [[]]
    with pytest.raises(ValueError):
        partir_referencias(refs, 0)


@necesita_node
def test_la_web_y_el_pptx_tienen_las_mismas_diapositivas(sitio: Path) -> None:
    for p in presentaciones():
        carpeta = sitio / "temas" / p.tema_id
        web = (carpeta / "index.html").read_text("utf-8")
        secciones = re.findall(r'<section id="d(\d+)"', web)
        pptx = textos_de_pptx(next(carpeta.glob("*.pptx")))
        assert len(secciones) == len(pptx)
        assert secciones == [str(i) for i in range(1, len(pptx) + 1)]
