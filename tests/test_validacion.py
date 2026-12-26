"""Una prueba, como mínimo, por cada regla de validación."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fabrica
import pytest
from PIL import Image

from cultura.config import cargar_config
from cultura.datos import cargar_tema, cargar_temas
from cultura.modelos import (
    Afirmacion,
    Clave,
    Dosier,
    Fuente,
    Grafo,
    Novedades,
    Ontologia,
    Pregunta,
    Preguntas,
    Presentacion,
    Tema,
    TestPublicado,
    Verificacion,
)
from cultura.validacion import (
    lineas_dominios_permitidos,
    nivel_de_url,
    v01_fuentes_minimas,
    v02_dominios,
    v03_cifras,
    v04_veredictos,
    v05_descartadas,
    v06_estructura,
    v07_respaldo,
    v08_visuales,
    v09_imagenes,
    v10_posturas,
    v11_preguntas,
    v12_correcta_larga,
    v13_comodines_y_repetidas,
    v14_qid_unicos,
    v15_dominios_permitidos,
    v16_grafo,
    v17_publicacion,
    validar_tema,
    validar_todo,
)

CONFIG = cargar_config()
NIVELES = CONFIG.fuentes.nivel_de_dominio()
LIMITES = CONFIG.sistema.presentacion


def test_el_tema_de_prueba_es_valido(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    temas = cargar_temas(tmp_path)
    assert validar_tema(temas[0], CONFIG, temas) == []


def test_falta_un_archivo_y_hasta(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path, hasta="verificacion")
    temas = cargar_temas(tmp_path)
    assert validar_tema(temas[0], CONFIG, temas, hasta="verificacion") == []
    fallos = validar_tema(temas[0], CONFIG, temas)
    assert any("falta grafo.json" in f.mensaje for f in fallos)


def test_campo_desconocido_es_error_de_formato(tmp_path: Path) -> None:
    datos = fabrica.tema()
    datos["inventado"] = 1
    fabrica.escribir_tema(tmp_path, tema=datos)
    temas = cargar_temas(tmp_path)
    fallos = validar_tema(temas[0], CONFIG, temas)
    assert fallos and fallos[0].regla == "FORMATO"


# V01 ------------------------------------------------------------------------


def afirmacion_con(fuentes: list[dict[str, Any]], tipo: str = "hecho") -> Afirmacion:
    datos = fabrica.afirmacion(1, tipo)
    datos["fuentes"] = fuentes
    return Afirmacion.model_validate(datos)


def test_v01_pasa_con_dos_editores_y_nivel_alto() -> None:
    assert v01_fuentes_minimas([Afirmacion.model_validate(fabrica.afirmacion(1))], 2) == []


def test_v01_mismo_editor_cuenta_una_vez() -> None:
    afirmacion = afirmacion_con(
        [
            fabrica.fuente("https://ine.es/a", "INE", 1),
            fabrica.fuente("https://ine.es/b", "ine ", 1),
        ]
    )
    assert v01_fuentes_minimas([afirmacion], 2)


def test_v01_el_nivel_4_no_cuenta() -> None:
    afirmacion = afirmacion_con(
        [
            fabrica.fuente("https://ine.es/a", "INE", 1),
            fabrica.fuente("https://es.wikipedia.org/wiki/X", "Wikipedia", 4),
        ]
    )
    assert v01_fuentes_minimas([afirmacion], 2)


def test_v01_exige_una_de_nivel_1_o_2() -> None:
    afirmacion = afirmacion_con(
        [
            fabrica.fuente("https://efe.com/a", "EFE", 3),
            fabrica.fuente("https://bbc.com/b", "BBC", 3),
        ]
    )
    assert any("nivel 1 o 2" in f for f in v01_fuentes_minimas([afirmacion], 2))


def test_v01_cuenta_las_fuentes_nuevas_del_verificador() -> None:
    afirmacion = afirmacion_con([fabrica.fuente("https://ine.es/a", "INE", 1)])
    nueva = Fuente.model_validate(fabrica.fuente("https://boe.es/x", "BOE", 1))
    assert v01_fuentes_minimas([afirmacion], 2, {"A01": [nueva]}) == []


# V02 ------------------------------------------------------------------------


def test_v02_dominio_y_nivel() -> None:
    assert nivel_de_url("https://www.datos.ine.es/x", NIVELES) == 1
    assert nivel_de_url("https://scielo.isciii.es/x", NIVELES) == 2
    buena = Fuente.model_validate(fabrica.fuente("https://www.ine.es/a", "INE", 1))
    ajena = Fuente.model_validate(fabrica.fuente("https://blog.ejemplo.org/a", "Blog", 2))
    mal_nivel = Fuente.model_validate(fabrica.fuente("https://britannica.com/a", "B", 1))
    parecida = Fuente.model_validate(fabrica.fuente("https://falsoine.es/a", "X", 1))
    assert v02_dominios([("A01", buena)], NIVELES) == []
    assert "no está en fuentes.yaml" in v02_dominios([("A01", ajena)], NIVELES)[0]
    assert "es de nivel 2" in v02_dominios([("A01", mal_nivel)], NIVELES)[0]
    assert v02_dominios([("A01", parecida)], NIVELES)


# V03 ------------------------------------------------------------------------


def test_v03_cifra_completa() -> None:
    completa = Afirmacion.model_validate(fabrica.afirmacion(5, "cifra"))
    assert v03_cifras([completa]) == []
    datos = fabrica.afirmacion(5, "cifra")
    datos["cifra"] = {"valor": 3, "unidad": "km"}
    assert "año" in v03_cifras([Afirmacion.model_validate(datos)])[0]
    del datos["cifra"]
    assert v03_cifras([Afirmacion.model_validate(datos)])


def test_cifra_fuera_de_su_tipo_no_se_admite() -> None:
    datos = fabrica.afirmacion(1)
    datos["cifra"] = {"valor": 1, "unidad": "m", "anio": 2020}
    with pytest.raises(ValueError, match="cifra"):
        Afirmacion.model_validate(datos)


# V04 y V05 ------------------------------------------------------------------


def test_v04_veredictos() -> None:
    dosier = Dosier.model_validate(fabrica.dosier())
    verificacion = fabrica.verificacion()
    assert v04_veredictos(dosier, Verificacion.model_validate(verificacion)) == []
    verificacion["afirmaciones"].pop()
    verificacion["rehacer"] = True
    verificacion["neutralidad"]["veredicto"] = "corregir"
    fallos = v04_veredictos(dosier, Verificacion.model_validate(verificacion))
    assert any("sin veredicto: A12" in f for f in fallos)
    assert any("rehacer" in f for f in fallos)
    assert any("neutralidad" in f for f in fallos)


def test_v04_corregida_sin_motivo() -> None:
    verificacion = fabrica.verificacion()
    verificacion["afirmaciones"][0]["veredicto"] = "corregida"
    fallos = v04_veredictos(
        Dosier.model_validate(fabrica.dosier()), Verificacion.model_validate(verificacion)
    )
    assert any("motivo" in f for f in fallos)


def test_v05_maximo_de_descartadas() -> None:
    verificacion = fabrica.verificacion()
    for afirmacion in verificacion["afirmaciones"][:3]:
        afirmacion.update(veredicto="descartada", motivo="no lo dice")
    assert v05_descartadas(Verificacion.model_validate(verificacion), 0.25) == []  # 3/12
    verificacion["afirmaciones"][3].update(veredicto="descartada", motivo="no lo dice")
    assert v05_descartadas(Verificacion.model_validate(verificacion), 0.25)  # 4/12


# V06 a V08 ------------------------------------------------------------------


def test_v06_numero_orden_y_palabras() -> None:
    datos = fabrica.presentacion()
    assert v06_estructura(Presentacion.model_validate(datos), LIMITES) == []
    corta = {**datos, "diapositivas": datos["diapositivas"][:2] + datos["diapositivas"][-1:]}
    assert "3 diapositivas" in v06_estructura(Presentacion.model_validate(corta), LIMITES)[0]
    desordenada = {**datos, "diapositivas": datos["diapositivas"][::-1]}
    assert any(
        "empezar" in f for f in v06_estructura(Presentacion.model_validate(desordenada), LIMITES)
    )
    datos["diapositivas"][3]["titulo"] = "palabra " * 90
    assert any("palabras" in f for f in v06_estructura(Presentacion.model_validate(datos), LIMITES))


def test_v06_contexto_en_su_sitio_y_explicacion_con_medida() -> None:
    datos = fabrica.presentacion()
    sin_contexto = {**datos, "diapositivas": [datos["diapositivas"][0], *datos["diapositivas"][2:]]}
    assert any(
        "contexto" in f
        for f in v06_estructura(Presentacion.model_validate(sin_contexto), LIMITES)
    )
    datos["diapositivas"][4]["notas"] = "Muy corta."
    fallos = v06_estructura(Presentacion.model_validate(datos), LIMITES)
    assert any("diapositiva 5: la explicación" in f for f in fallos)
    datos["diapositivas"][4]["notas"] = "palabra " * (LIMITES.max_palabras_notas + 1)
    assert any("explicación" in f for f in v06_estructura(Presentacion.model_validate(datos), LIMITES))
    datos["diapositivas"][4]["notas"] = fabrica.NOTAS
    datos["diapositivas"][0]["notas"] = ""  # la portada no la necesita
    assert v06_estructura(Presentacion.model_validate(datos), LIMITES) == []


def test_v07_dato_sin_respaldo_o_descartado() -> None:
    verificacion = Verificacion.model_validate(fabrica.verificacion())
    datos = fabrica.presentacion()
    assert v07_respaldo(Presentacion.model_validate(datos), verificacion) == []
    datos["diapositivas"][3]["hitos"][0]["afirmaciones"] = []
    datos["diapositivas"][4]["afirmaciones"] = ["A99"]
    fallos = v07_respaldo(Presentacion.model_validate(datos), verificacion)
    assert any("elemento 1" in f for f in fallos)
    assert any("A99" in f for f in fallos)
    descartada = fabrica.verificacion()
    descartada["afirmaciones"][0].update(veredicto="descartada", motivo="no")
    assert v07_respaldo(
        Presentacion.model_validate(fabrica.presentacion()), Verificacion.model_validate(descartada)
    )


def test_v08_proporcion_visual() -> None:
    datos = fabrica.presentacion()
    assert v08_visuales(Presentacion.model_validate(datos), LIMITES) == []
    mito = {
        "tipo": "mito",
        "titulo": "Mito",
        "afirmaciones": ["A01"],
        "se_cree": {"texto": "x", "afirmaciones": ["A01"]},
        "se_sabe": {"texto": "y", "afirmaciones": ["A02"]},
    }
    datos["diapositivas"][3:6] = [mito, mito, mito]
    assert any("visuales" in f for f in v08_visuales(Presentacion.model_validate(datos), LIMITES))


def test_v08_variedad_y_cronologias() -> None:
    datos = fabrica.presentacion()
    cronologia = datos["diapositivas"][3]
    assert cronologia["tipo"] == "cronologia"
    datos["diapositivas"].insert(4, cronologia)
    fallos = v08_visuales(Presentacion.model_validate(datos), LIMITES)
    assert any("cronologías" in f for f in fallos)
    datos = fabrica.presentacion()
    datos["diapositivas"][4:7] = [datos["diapositivas"][5]] * 3  # tres procesos, sin cifras ni mapa
    fallos = v08_visuales(Presentacion.model_validate(datos), LIMITES)
    assert any("3 diapositivas proceso" in f for f in fallos)
    datos = fabrica.presentacion()
    datos["diapositivas"] = [d for d in datos["diapositivas"] if d["tipo"] not in ("foto", "fichas", "imagen_comentada")]
    fallos = v08_visuales(Presentacion.model_validate(datos), LIMITES)
    assert any("tipos de diapositiva" in f for f in fallos)


def test_v08_minimo_de_imagenes() -> None:
    datos = fabrica.presentacion()
    for diapositiva in datos["diapositivas"]:
        if diapositiva["tipo"] == "fichas":
            for ficha in diapositiva["fichas"]:
                ficha["imagen"] = None
    fallos = v08_visuales(Presentacion.model_validate(datos), LIMITES)
    assert any("3 diapositivas con imagen" in f for f in fallos)


def test_un_solo_destacado() -> None:
    datos = fabrica.presentacion()
    datos["diapositivas"][4]["cifras"][1]["destacado"] = True
    with pytest.raises(ValueError, match="un solo elemento"):
        Presentacion.model_validate(datos)


# V09 ------------------------------------------------------------------------


def test_v09_imagenes(tmp_path: Path) -> None:
    carpeta = fabrica.escribir_tema(tmp_path)
    datos = fabrica.presentacion()
    assert v09_imagenes(Presentacion.model_validate(datos), carpeta) == []
    datos["imagenes"][0].update(licencia="CC BY-NC 4.0", autor="", alt="")
    fallos = v09_imagenes(Presentacion.model_validate(datos), carpeta)
    assert len(fallos) == 3
    datos = fabrica.presentacion()
    datos["diapositivas"][0]["imagen"] = "I9"
    assert any("I9" in f for f in v09_imagenes(Presentacion.model_validate(datos), carpeta))


def test_v09_peso_y_formato(tmp_path: Path) -> None:
    carpeta = fabrica.escribir_tema(tmp_path)
    ruido = Image.effect_noise((1400, 1400), 100).convert("RGB")
    ruido.save(carpeta / "medios" / "i1.jpg", "JPEG", quality=100)
    assert any(
        "pesa" in f
        for f in v09_imagenes(Presentacion.model_validate(fabrica.presentacion()), carpeta)
    )
    Image.new("RGB", (8, 8)).save(carpeta / "medios" / "i1.jpg", "PNG")
    assert any(
        "JPEG" in f
        for f in v09_imagenes(Presentacion.model_validate(fabrica.presentacion()), carpeta)
    )


# V10 ------------------------------------------------------------------------


def test_v10_posturas() -> None:
    dosier = fabrica.dosier()
    dosier["polemico"] = True
    assert v10_posturas(Dosier.model_validate(dosier), None, None)
    postura = {
        "quien": "Unos",
        "que_sostiene": "a" * 100,
        "argumentos": [],
        "afirmaciones": ["A01"],
    }
    dosier["posturas"] = [postura, {**postura, "quien": "Otros", "que_sostiene": "b" * 120}]
    assert v10_posturas(Dosier.model_validate(dosier), None, None) == []
    dosier["posturas"][1]["que_sostiene"] = "b" * 130
    assert "difieren" in v10_posturas(Dosier.model_validate(dosier), None, None)[0]
    dosier["posturas"][1]["que_sostiene"] = "b" * 110
    presentacion = Presentacion.model_validate(fabrica.presentacion())
    assert (
        "falta la diapositiva" in v10_posturas(Dosier.model_validate(dosier), None, presentacion)[0]
    )


# V11 a V13 ------------------------------------------------------------------


def preguntas_de_prueba() -> Preguntas:
    return Preguntas.model_validate(fabrica.preguntas())


def test_v11_preguntas() -> None:
    tema = Tema.model_validate(fabrica.tema())
    verificacion = Verificacion.model_validate(fabrica.verificacion())
    presentacion = Presentacion.model_validate(fabrica.presentacion())
    assert v11_preguntas(preguntas_de_prueba(), tema, verificacion, presentacion, 6, 4) == []
    datos = fabrica.preguntas()
    datos["preguntas"][0]["opciones"] = ["Uno", "uno", "Tres", "Cuatro"]
    datos["preguntas"][1]["opciones"] = ["Uno", "Dos", "Tres"]
    datos["preguntas"][2]["diapositiva"] = 12
    datos["preguntas"][3]["afirmaciones"] = ["A77"]
    datos["preguntas"][4]["correcta"] = 7
    fallos = v11_preguntas(Preguntas.model_validate(datos), tema, verificacion, presentacion, 6, 4)
    assert len(fallos) == 5
    datos["preguntas"].pop()
    assert any(
        "5 preguntas" in f
        for f in v11_preguntas(
            Preguntas.model_validate(datos), tema, verificacion, presentacion, 6, 4
        )
    )


def test_v12_correcta_mas_larga() -> None:
    datos = fabrica.preguntas()
    assert v12_correcta_larga(Preguntas.model_validate(datos).preguntas) == []
    for pregunta in datos["preguntas"][:3]:
        pregunta["correcta"] = 0
    assert v12_correcta_larga(Preguntas.model_validate(datos).preguntas)


def test_v13_comodines_y_casi_iguales() -> None:
    datos = fabrica.preguntas()
    propias = Preguntas.model_validate(datos).preguntas
    assert v13_comodines_y_repetidas(propias, []) == []
    datos["preguntas"][0]["opciones"][3] = "Ninguna de las anteriores"
    assert (
        "anteriores" in v13_comodines_y_repetidas(Preguntas.model_validate(datos).preguntas, [])[0]
    )
    copia = Pregunta.model_validate({**fabrica.preguntas()["preguntas"][0], "id": "2026-12-01-P1"})
    copia.enunciado = copia.enunciado.upper()
    assert any("casi igual" in f for f in v13_comodines_y_repetidas(propias, [copia]))


# V14 a V16 ------------------------------------------------------------------


def test_v14_qid_repetido() -> None:
    uno = Tema.model_validate(fabrica.tema())
    otro = Tema.model_validate(fabrica.tema("2026-12-23-otro-tema", 2))
    assert v14_qid_unicos([uno, otro])
    otro.qid = "Q2"
    assert v14_qid_unicos([uno, otro]) == []


def test_v15_dominios_permitidos() -> None:
    texto = "\n".join(lineas_dominios_permitidos(CONFIG.fuentes))
    assert v15_dominios_permitidos(texto, CONFIG.fuentes) == []
    assert v15_dominios_permitidos(texto + "\nextra.com", CONFIG.fuentes)


def test_v16_grafo() -> None:
    verificacion = Verificacion.model_validate(fabrica.verificacion())
    ontologia = Ontologia.model_validate_json(fabrica.ONTOLOGIA_BASE.read_bytes())
    datos = fabrica.grafo()
    assert v16_grafo(Grafo.model_validate(datos), verificacion, [], ontologia) == []
    datos["relaciones"].append(
        {"origen": "E01", "tipo": "x", "destino": "E09", "afirmacion": "A55"}
    )
    datos["conexiones"] = [{"tema_id": "2026-12-01-otro", "por": "E01", "frase": "Algo"}]
    fallos = v16_grafo(Grafo.model_validate(datos), verificacion, [], ontologia)
    # entidad que no existe, afirmación no publicada, relación fuera de la ontología y conexión
    assert len(fallos) == 4
    otro = ["2026-12-01-otro"]
    assert len(v16_grafo(Grafo.model_validate(datos), verificacion, otro, ontologia)) == 3


# V17 ------------------------------------------------------------------------


def novedad_tema(base: str) -> dict[str, Any]:
    return {
        "id": f"tema:{fabrica.TEMA_ID}",
        "tipo": "tema",
        "fecha": fabrica.FECHA,
        "titulo": "Tema de prueba",
        "resumen": ["a", "b", "c"],
        "sala": "Historia",
        "ambito": "España",
        "pieza": 1,
        "color": "#8A2B1D",
        "url": f"{base}temas/{fabrica.TEMA_ID}/",
        "pptx": f"{base}temas/{fabrica.TEMA_ID}/x.pptx",
        "imagen": None,
        "imagen_alt": None,
        "imagen_credito": None,
    }


def test_v17_publicacion(tmp_path: Path) -> None:
    base = "https://ejemplo.org/cultura/"
    fabrica.escribir_tema(tmp_path)
    temas = cargar_temas(tmp_path)
    test = TestPublicado(
        id="2026-S52",
        fecha="2026-12-27",
        semilla=1,  # type: ignore[arg-type]
        preguntas=["2026-12-22-P1"],
    )
    clave = Clave.model_validate(
        {
            "id": "2026-S52",
            "fecha": "2026-12-27",
            "preguntas": [
                {
                    "id": "2026-12-22-P1",
                    "correcta": 1,
                    "tema_id": fabrica.TEMA_ID,
                    "categoria": "historia",
                    "ambito": "espana",
                    "dificultad": "media",
                    "edad_dias": 5,
                }
            ],
        }
    )
    novedad_test = {
        "id": "test:2026-S52",
        "tipo": "test",
        "fecha": "2026-12-27",
        "titulo": "Test de la semana 52",
        "url": f"{base}tests/2026-S52/",
        "n_preguntas": 1,
        "n_recientes": 1,
    }
    novedades = Novedades.model_validate({"elementos": [novedad_tema(base), novedad_test]})
    direcciones = [novedad_tema(base)["url"], novedad_tema(base)["pptx"], novedad_test["url"]]
    existe = dict.fromkeys(direcciones, True)
    assert v17_publicacion(novedades, {"2026-S52": clave}, temas, [test], base, existe) == []
    assert v17_publicacion(novedades, {}, temas, [test], base, existe) == [
        "test 2026-S52: falta clave.json"
    ]
    clave.preguntas[0].correcta = 0
    assert v17_publicacion(novedades, {"2026-S52": clave}, temas, [test], base, existe)
    clave.preguntas[0].correcta = 1
    assert v17_publicacion(novedades, {"2026-S52": clave}, temas, [test], "https://otra/", existe)
    with pytest.raises(ValueError):
        Novedades.model_validate({"elementos": [novedad_test] * 15})


def test_v17_una_pregunta_retirada_sale_de_la_clave(tmp_path: Path) -> None:
    base = "https://ejemplo.org/cultura/"
    fabrica.escribir_tema(tmp_path)
    ruta = tmp_path / "temas" / fabrica.TEMA_ID / "preguntas.json"
    preguntas = json.loads(ruta.read_text("utf-8"))
    preguntas["preguntas"][0]["retirada"] = True
    ruta.write_text(json.dumps(preguntas, ensure_ascii=False), "utf-8")
    temas = cargar_temas(tmp_path)
    test = TestPublicado(
        id="2026-S52",
        fecha="2026-12-27",
        semilla=1,  # type: ignore[arg-type]
        preguntas=["2026-12-22-P1", "2026-12-22-P2"],
    )

    def en_clave(pregunta: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": pregunta["id"],
            "correcta": pregunta["correcta"],
            "tema_id": fabrica.TEMA_ID,
            "categoria": "historia",
            "ambito": "espana",
            "dificultad": pregunta["dificultad"],
            "edad_dias": 5,
        }

    con_retirada = Clave.model_validate({
        "id": "2026-S52", "fecha": "2026-12-27",
        "preguntas": [en_clave(p) for p in preguntas["preguntas"][:2]],
    })
    sin_retirada = Clave.model_validate({
        "id": "2026-S52", "fecha": "2026-12-27",
        "preguntas": [en_clave(preguntas["preguntas"][1])],
    })
    novedades = Novedades.model_validate({"elementos": []})
    assert v17_publicacion(novedades, {"2026-S52": sin_retirada}, temas, [test], base, {}) == []
    assert v17_publicacion(novedades, {"2026-S52": con_retirada}, temas, [test], base, {}) == [
        "test 2026-S52: clave.json no coincide con tests.jsonl"
    ]


# Coherencia y validación completa ------------------------------------------


def test_validar_todo_con_catalogo_y_tests(tmp_path: Path) -> None:
    fabrica.escribir_tema(tmp_path)
    cabecera = "id,titulo,pregunta,ambito,categoria,qid,sitelinks,origen,estado,motivo\n"
    fila = "espana-historia-001,Tema de prueba,¿Cómo?,espana,historia,Q1,10,prueba,publicado,\n"
    (tmp_path / "catalogo.csv").write_text(cabecera + fila, "utf-8")
    (tmp_path / "tests.jsonl").write_text(
        '{"id": "2026-S52", "fecha": "2026-12-27", "semilla": 1, "preguntas": ["2026-12-22-P1"]}\n',
        "utf-8",
    )
    assert validar_todo(tmp_path, CONFIG) == []
    (tmp_path / "catalogo.csv").write_text(
        cabecera + fila.replace("publicado", "pendiente"), "utf-8"
    )
    (tmp_path / "tests.jsonl").write_text(
        '{"id": "2026-S52", "fecha": "2026-12-27", "semilla": 1, "preguntas": ["2026-12-22-P9"]}\n',
        "utf-8",
    )
    reglas = {f.regla for f in validar_todo(tmp_path, CONFIG)}
    assert reglas == {"CATALOGO", "FORMATO"}


def test_carga_tema_con_json_roto(tmp_path: Path) -> None:
    carpeta = fabrica.escribir_tema(tmp_path)
    (carpeta / "grafo.json").write_text("{", "utf-8")
    assert cargar_tema(carpeta).errores_formato
