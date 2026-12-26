"""Crea los temas DEMO de `ejemplos/demo/` para probar la construcción.

DEMO: este contenido no ha pasado por el documentalista ni por el verificador y
no se publica nunca. La publicación solo lee `datos/`. Sirve para ver cómo se
dibuja cada tipo de diapositiva, el PPTX y el test.

    python ejemplos/crear_demo.py            # escribe los JSON
    python ejemplos/crear_demo.py --imagenes # además descarga las imágenes de Commons
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
DEMO = RAIZ / "ejemplos" / "demo"
CONSULTA = "2026-12-20"
AVISO = "DEMO: contenido de prueba que no ha pasado por el documentalista ni el verificador."

BRITANNICA = "Encyclopaedia Britannica"
TRECCANI = "Treccani"
NOBEL = "Fundación Nobel"

TABLA = "2026-12-21-demo-la-tabla-periodica"
CURIE = "2026-12-22-demo-marie-curie"


def fuente(url: str, editor: str, nivel: int, titulo: str, apoyo: str) -> dict[str, Any]:
    return {"url": url, "titulo": titulo, "editor": editor, "nivel": nivel,
            "consultada": CONSULTA, "apoyo": apoyo}


def fuentes_tabla(apoyo: str) -> list[dict[str, Any]]:
    return [
        fuente("https://www.britannica.com/science/periodic-table", BRITANNICA, 2,
               "Periodic table", apoyo),
        fuente("https://www.treccani.it/enciclopedia/sistema-periodico/", TRECCANI, 2,
               "Sistema periodico", apoyo),
    ]


def fuentes_curie(apoyo: str) -> list[dict[str, Any]]:
    return [
        fuente("https://www.britannica.com/biography/Marie-Curie", BRITANNICA, 2,
               "Marie Curie", apoyo),
        fuente("https://www.nobelprize.org/prizes/physics/1903/marie-curie/biographical/", NOBEL, 1,
               "Marie Curie – Biographical", apoyo),
    ]


def afirmaciones(lista: list[tuple[str, str, bool, bool, dict[str, Any] | None]], fuentes: Any) -> list[dict[str, Any]]:
    resultado = []
    for numero, (texto, tipo, nucleo, caduca, cifra) in enumerate(lista, start=1):
        datos: dict[str, Any] = {"id": f"A{numero:02d}", "texto": texto, "tipo": tipo,
                                 "nucleo": nucleo, "caduca": caduca,
                                 "fuentes": fuentes("Lo cuenta la página, resumido aquí.")}
        if cifra is not None:
            datos["cifra"] = cifra
        resultado.append(datos)
    return resultado


def verificar(dosier: dict[str, Any], cambios: dict[str, tuple[str, str, str]]) -> dict[str, Any]:
    """Todo confirmado salvo los `cambios`: id → (veredicto, texto_final, motivo)."""
    salida = []
    for afirmacion in dosier["afirmaciones"]:
        veredicto, texto, motivo = cambios.get(afirmacion["id"], ("confirmada", afirmacion["texto"], None))  # type: ignore[arg-type]
        salida.append({"id": afirmacion["id"], "veredicto": veredicto, "texto_final": texto,
                       "paginas_abiertas": [f["url"] for f in afirmacion["fuentes"]],
                       "fuentes_nuevas": [], "motivo": motivo})
    return {"tema_id": dosier["tema_id"], "rehacer": False, "motivo_rehacer": None,
            "polemico": dosier["polemico"], "afirmaciones": salida,
            "neutralidad": {"veredicto": "correcta", "notas": []}}


def a(*ids: int) -> list[str]:
    return [f"A{i:02d}" for i in ids]


def tema_tabla() -> dict[str, Any]:
    tema = {"id": TABLA, "numero": 1, "fecha": TABLA[:10], "catalogo_id": "global-ciencia-demo-1",
            "titulo": "DEMO · La tabla periódica", "pregunta": "¿Cómo se ordenan los elementos químicos?",
            "qid": "Q10693", "ambito": "global", "categoria": "ciencia", "prob_ambito": 0.06,
            "prob_categoria": 0.11, "semilla": 1, "version_pesos": "demo0001"}
    lista: list[tuple[str, str, bool, bool, dict[str, Any] | None]] = [
        ("La tabla periódica ordena los elementos químicos por su número atómico y agrupa los de propiedades parecidas.", "definicion", True, False, None),
        ("Dmitri Mendeléiev presentó su sistema periódico en 1869.", "fecha", True, False, None),
        ("Mendeléiev ordenó los elementos por su masa atómica.", "hecho", True, False, None),
        ("Mendeléiev dejó huecos para elementos aún no descubiertos y predijo sus propiedades.", "hecho", True, False, None),
        ("El galio, previsto por Mendeléiev como «eka-aluminio», se descubrió en 1875.", "fecha", True, False, None),
        ("El germanio, previsto como «eka-silicio», se descubrió en 1886.", "fecha", False, False, None),
        ("Lothar Meyer publicó en 1870 una tabla parecida, elaborada de forma independiente.", "hecho", True, False, None),
        ("En 1882 la Royal Society concedió la Medalla Davy a Mendeléiev y a Meyer.", "fecha", False, False, None),
        ("Henry Moseley mostró en 1913 que el orden correcto lo da el número atómico.", "fecha", True, False, None),
        ("Lavoisier publicó en 1789 una lista de 33 sustancias simples.", "cifra", False, False, {"valor": 33, "unidad": "sustancias simples", "anio": 1789}),
        ("En 1869 se conocían 63 elementos.", "cifra", False, False, {"valor": 63, "unidad": "elementos", "anio": 1869}),
        ("La tabla tiene hoy 118 elementos confirmados.", "cifra", True, True, {"valor": 118, "unidad": "elementos", "anio": 2016}),
        ("En 2016 la IUPAC aprobó los nombres de los elementos 113, 115, 117 y 118, que completaron el séptimo periodo.", "fecha", False, False, None),
        ("Las columnas de la tabla se llaman grupos y las filas, periodos.", "definicion", False, False, None),
        ("Muchos historiadores dan la prioridad a Mendeléiev porque sus predicciones se cumplieron.", "interpretacion", False, False, None),
        ("Otros sostienen que Meyer merece un reconocimiento parecido porque llegó casi a la vez a una ordenación similar.", "interpretacion", False, False, None),
        ("Mendeléiev era profesor de química en la Universidad de San Petersburgo.", "hecho", False, False, None),
        ("Meyer fue químico alemán y profesor en la Universidad de Tubinga.", "hecho", False, False, None),
        ("El elemento 101 se llama mendelevio en honor a Mendeléiev.", "hecho", False, False, None),
        ("Mendeléiev vio la tabla completa en un sueño.", "hecho", False, False, None),
    ]
    dosier = {
        "tema_id": TABLA, "pregunta_guia": "¿Cómo se ordenan los elementos químicos?", "polemico": True,
        "afirmaciones": afirmaciones(lista, fuentes_tabla),
        "posturas": [
            {"quien": "Quienes dan la prioridad a Mendeléiev",
             "que_sostiene": "Sus predicciones del galio y el germanio demostraron el valor de su tabla.",
             "argumentos": ["Dejó huecos y acertó las propiedades."], "afirmaciones": a(15, 4, 5, 6)},
            {"quien": "Quienes reivindican también a Meyer",
             "que_sostiene": "Llegó casi a la vez y por su cuenta a una ordenación muy parecida.",
             "argumentos": ["La Royal Society premió a los dos."], "afirmaciones": a(16, 7, 8)},
        ],
        "dudas": [AVISO], "dominios_que_faltan": ["iupac.org"],
    }
    verificacion = verificar(dosier, {
        "A20": ("descartada", "", "Ninguna fuente de la lista lo sostiene; es una anécdota sin respaldo."),
        "A13": ("corregida", "En 2016 la IUPAC aprobó los nombres de los elementos 113, 115, 117 y 118.",
                "Las fuentes no dicen que completaran el periodo en esa fecha."),
    })
    grafo = {
        "tema_id": TABLA,
        "entidades": [
            {"clave": "E01", "qid": "Q10693", "nombre": "Tabla periódica", "tipo": "concepto"},
            {"clave": "E02", "qid": "Q9106", "nombre": "Dmitri Mendeléiev", "tipo": "persona"},
            {"clave": "E03", "qid": "Q76562", "nombre": "Lothar Meyer", "tipo": "persona"},
            {"clave": "E04", "qid": "Q1094", "nombre": "Galio", "tipo": "concepto"},
            {"clave": "E05", "qid": "Q867", "nombre": "Germanio", "tipo": "concepto"},
        ],
        "relaciones": [
            {"origen": "E02", "tipo": "creó", "destino": "E01", "afirmacion": "A02"},
            {"origen": "E03", "tipo": "publicó una versión de", "destino": "E01", "afirmacion": "A07"},
            {"origen": "E02", "tipo": "predijo", "destino": "E04", "afirmacion": "A05"},
            {"origen": "E02", "tipo": "predijo", "destino": "E05", "afirmacion": "A06"},
        ],
        "conexiones": [],
    }
    presentacion = {
        "tema_id": TABLA,
        "diapositivas": [
            {"tipo": "portada", "titulo": "DEMO · La tabla periódica",
             "gancho": "Un químico dejó huecos en su tabla y acertó qué iba a llenarlos.",
             "imagen": "I1", "notas": AVISO, "afirmaciones": a(4)},
            {"tipo": "idea_clave", "titulo": "Una tabla que predecía", "afirmaciones": a(1, 4),
             "notas": "La tabla no solo ordena: anticipa lo que falta.",
             "frases": [
                 {"texto": "Ordena los elementos por número atómico y agrupa los parecidos.", "afirmaciones": a(1)},
                 {"texto": "Mendeléiev la presentó en 1869 y dejó huecos para lo que faltaba.", "afirmaciones": a(2, 4)},
                 {"texto": "El galio y el germanio confirmaron sus predicciones.", "afirmaciones": a(5, 6)},
             ]},
            {"tipo": "cronologia", "titulo": "De 33 sustancias a 118 elementos", "afirmaciones": a(10, 12),
             "notas": "Lavoisier todavía incluía en su lista la luz y el calórico.",
             "hitos": [
                 {"cuando": "1789", "que": "Lavoisier enumera 33 sustancias simples", "afirmaciones": a(10)},
                 {"cuando": "1869", "que": "Mendeléiev presenta su sistema", "afirmaciones": a(2), "destacado": True},
                 {"cuando": "1875", "que": "Se descubre el galio", "afirmaciones": a(5)},
                 {"cuando": "1886", "que": "Se descubre el germanio", "afirmaciones": a(6)},
                 {"cuando": "1913", "que": "Moseley: manda el número atómico", "afirmaciones": a(9)},
                 {"cuando": "2016", "que": "Nombres de los últimos cuatro", "afirmaciones": a(13)},
             ]},
            {"tipo": "grafico", "titulo": "Cada vez más elementos conocidos", "forma": "barras",
             "unidad": "Elementos o sustancias simples conocidos", "fuente": "Britannica y Treccani",
             "afirmaciones": a(10, 11, 12), "notas": "",
             "puntos": [
                 {"etiqueta": "1789", "valor": 33, "afirmaciones": a(10)},
                 {"etiqueta": "1869", "valor": 63, "afirmaciones": a(11), "destacado": True},
                 {"etiqueta": "Hoy", "valor": 118, "afirmaciones": a(12)},
             ]},
            {"tipo": "fichas", "titulo": "Dos químicos, la misma idea", "afirmaciones": a(2, 7), "notas": "",
             "fichas": [
                 {"nombre": "Dmitri Mendeléiev", "texto": "Profesor en San Petersburgo. Presentó su sistema en 1869.",
                  "imagen": "I2", "afirmaciones": a(17, 2)},
                 {"nombre": "Lothar Meyer", "texto": "Profesor en Tubinga. Publicó una tabla parecida en 1870.",
                  "imagen": "I3", "afirmaciones": a(18, 7)},
             ]},
            {"tipo": "comparativa", "titulo": "Frente a frente", "afirmaciones": a(2, 7), "notas": "",
             "columnas": ["Mendeléiev", "Meyer"],
             "filas": [
                 {"criterio": "Publicación", "valores": ["1869", "1870"], "afirmaciones": a(2, 7)},
                 {"criterio": "Predijo elementos", "valores": ["Sí, con sus propiedades", "No"], "afirmaciones": a(4)},
                 {"criterio": "Medalla Davy", "valores": ["1882", "1882"], "afirmaciones": a(8)},
                 {"criterio": "Un elemento lleva su nombre", "valores": ["Mendelevio (101)", "No"], "afirmaciones": a(19)},
             ]},
            {"tipo": "posturas", "titulo": "¿A quién se debe la tabla?", "afirmaciones": a(15, 16), "notas": "",
             "posturas": [
                 {"quien": "Quienes priorizan a Mendeléiev",
                  "texto": "Sus predicciones del galio y el germanio se cumplieron.", "afirmaciones": a(15, 5, 6)},
                 {"quien": "Quienes reivindican a Meyer",
                  "texto": "Llegó a una ordenación parecida casi a la vez.", "afirmaciones": a(16, 7)},
             ]},
            {"tipo": "resumen", "titulo": "Para recordar", "afirmaciones": a(1), "notas": "",
             "puntos": [
                 {"texto": "Ordena por número atómico.", "afirmaciones": a(1, 9)},
                 {"texto": "Mendeléiev la presentó en 1869.", "afirmaciones": a(2)},
                 {"texto": "Sus huecos anunciaban elementos.", "afirmaciones": a(4)},
                 {"texto": "Meyer llegó a una idea parecida.", "afirmaciones": a(7)},
                 {"texto": "Hoy tiene 118 elementos.", "afirmaciones": a(12)},
             ]},
        ],
        "imagenes": [],
    }
    preguntas = [
        ("¿En qué año presentó Mendeléiev su sistema periódico?", ["1789", "1869", "1913", "1886"], 1, "facil", a(2), 3),
        ("¿Qué criterio usó Mendeléiev para ordenar los elementos en su tabla?", ["El número atómico", "La masa atómica", "La densidad", "El año de descubrimiento"], 1, "media", a(3), 2),
        ("¿Qué elemento, previsto por Mendeléiev como «eka-aluminio», se descubrió en 1875?", ["El germanio", "El escandio", "El galio", "El radio"], 2, "media", a(5), 3),
        ("¿Quién mostró en 1913 que el orden de la tabla periódica lo da el número atómico?", ["Henry Moseley", "Lothar Meyer", "Antoine Lavoisier", "Ernest Rutherford"], 0, "dificil", a(9), 3),
        ("¿Qué químico alemán publicó en 1870 una tabla periódica parecida a la de Mendeléiev?", ["Robert Bunsen", "Lothar Meyer", "Fritz Haber", "August Kekulé"], 1, "facil", a(7), 5),
        ("En la tabla periódica, ¿cómo se llaman las columnas?", ["Periodos", "Series", "Bloques", "Grupos"], 3, "media", a(14), 2),
    ]
    return {"tema": tema, "dosier": dosier, "verificacion": verificacion, "grafo": grafo,
            "presentacion": presentacion, "preguntas": crear_preguntas(TABLA, preguntas),
            "imagenes": [
                ("I1", "File:Mendeleev's 1869 periodic table.png", "Facsímil de la tabla periódica de Mendeléiev de 1869"),
                ("I2", "File:Medeleeff by repin.jpg", "Retrato de Dmitri Mendeléiev pintado por Iliá Repin"),
                ("I3", "File:Lothar Meyer2.jpg", "Retrato de Lothar Meyer"),
            ]}


def tema_curie() -> dict[str, Any]:
    tema = {"id": CURIE, "numero": 2, "fecha": CURIE[:10], "catalogo_id": "europa-ciencia-demo-1",
            "titulo": "DEMO · Marie Curie", "pregunta": "¿Qué descubrió Marie Curie?",
            "qid": "Q7186", "ambito": "europa", "categoria": "ciencia", "prob_ambito": 0.30,
            "prob_categoria": 0.11, "semilla": 2, "version_pesos": "demo0001"}
    lista: list[tuple[str, str, bool, bool, dict[str, Any] | None]] = [
        ("Marie Curie nació en Varsovia en 1867.", "fecha", True, False, None),
        ("Se trasladó a París en 1891 para estudiar en la Sorbona.", "fecha", True, False, None),
        ("En 1898 descubrió con Pierre Curie el polonio y el radio.", "fecha", True, False, None),
        ("Llamó polonio al primero de esos elementos en honor a Polonia, su país natal.", "hecho", False, False, None),
        ("Recibió el Nobel de Física en 1903, compartido con Pierre Curie y Henri Becquerel.", "fecha", True, False, None),
        ("Recibió el Nobel de Química en 1911, en solitario.", "fecha", True, False, None),
        ("Fue la primera mujer que ganó un premio Nobel.", "hecho", True, False, None),
        ("Es la única persona con el Nobel en dos ciencias.", "hecho", True, True, None),
        ("Henri Becquerel descubrió la radiactividad en 1896.", "fecha", True, False, None),
        ("Marie Curie acuñó el término «radiactividad».", "hecho", False, False, None),
        ("Para aislar el radio trataron toneladas de pechblenda, un mineral de uranio.", "hecho", False, False, None),
        ("Separaban el mineral en fracciones químicas y medían su radiactividad con un electrómetro.", "hecho", False, False, None),
        ("La radiactividad de cada fracción indicaba dónde se concentraban los elementos nuevos.", "hecho", False, False, None),
        ("Murió en 1934 de una anemia aplásica atribuida a la exposición a la radiación.", "fecha", False, False, None),
        ("El polonio y el radio ocuparon huecos de la tabla periódica.", "hecho", False, False, None),
        ("En la fotografía, Marie y Pierre Curie aparecen en su laboratorio con el aparato que medía la radiactividad.", "hecho", False, False, None),
    ]
    dosier = {"tema_id": CURIE, "pregunta_guia": "¿Qué descubrió Marie Curie?", "polemico": False,
              "afirmaciones": afirmaciones(lista, fuentes_curie), "posturas": [],
              "dudas": [AVISO], "dominios_que_faltan": []}
    verificacion = verificar(dosier, {
        "A08": ("corregida", "Es la única persona con el Nobel en dos ciencias distintas: Física y Química.",
                "Precisa cuáles son las dos ciencias."),
    })
    grafo = {
        "tema_id": CURIE,
        "entidades": [
            {"clave": "E01", "qid": "Q7186", "nombre": "Marie Curie", "tipo": "persona"},
            {"clave": "E02", "qid": "Q37463", "nombre": "Pierre Curie", "tipo": "persona"},
            {"clave": "E03", "qid": "Q1108", "nombre": "Polonio", "tipo": "concepto"},
            {"clave": "E04", "qid": "Q1128", "nombre": "Radio", "tipo": "concepto"},
            {"clave": "E05", "qid": "Q270", "nombre": "Varsovia", "tipo": "lugar"},
            {"clave": "E06", "qid": "Q90", "nombre": "París", "tipo": "lugar"},
            {"clave": "E07", "qid": "Q10693", "nombre": "Tabla periódica", "tipo": "concepto"},
        ],
        "relaciones": [
            {"origen": "E01", "tipo": "nació en", "destino": "E05", "afirmacion": "A01"},
            {"origen": "E01", "tipo": "descubrió", "destino": "E03", "afirmacion": "A03"},
            {"origen": "E01", "tipo": "descubrió", "destino": "E04", "afirmacion": "A03"},
            {"origen": "E03", "tipo": "ocupó un hueco de", "destino": "E07", "afirmacion": "A15"},
        ],
        "conexiones": [
            {"tema_id": TABLA, "por": "E07",
             "frase": "El polonio y el radio que descubrió ocuparon huecos de la tabla periódica."},
        ],
    }
    presentacion = {
        "tema_id": CURIE,
        "diapositivas": [
            {"tipo": "portada", "titulo": "DEMO · Marie Curie",
             "gancho": "Midió lo invisible y encontró dos elementos nuevos.", "imagen": "I1",
             "notas": AVISO, "afirmaciones": a(3)},
            {"tipo": "idea_clave", "titulo": "Lo esencial", "afirmaciones": a(3), "notas": "",
             "frases": [
                 {"texto": "Nació en Varsovia en 1867 e investigó en París.", "afirmaciones": a(1, 2)},
                 {"texto": "En 1898 descubrió con Pierre Curie el polonio y el radio.", "afirmaciones": a(3)},
                 {"texto": "Fue la primera mujer con un Nobel, y ganó dos.", "afirmaciones": a(7, 5, 6)},
             ]},
            {"tipo": "mapa", "titulo": "De Varsovia a París", "region": "europa", "recorrido": True,
             "afirmaciones": a(1, 2), "notas": "",
             "lugares": [
                 {"nombre": "Varsovia", "lat": 52.23, "lon": 21.01, "texto": "Nace en 1867", "afirmaciones": a(1)},
                 {"nombre": "París", "lat": 48.857, "lon": 2.352, "texto": "Llega en 1891 para estudiar en la Sorbona",
                  "destacado": True, "afirmaciones": a(2)},
             ]},
            {"tipo": "cifras", "titulo": "Dos premios Nobel", "afirmaciones": a(5, 6, 8), "notas": "",
             "cifras": [
                 {"valor": "2", "unidad": "Nobel", "contexto": "en dos ciencias distintas", "destacado": True, "afirmaciones": a(8)},
                 {"valor": "1903", "contexto": "Física, compartido", "afirmaciones": a(5)},
                 {"valor": "1911", "contexto": "Química, en solitario", "afirmaciones": a(6)},
             ]},
            {"tipo": "proceso", "titulo": "Cómo se aisló el radio", "afirmaciones": a(11, 12, 13), "notas": "",
             "pasos": [
                 {"texto": "Tratar toneladas de pechblenda", "afirmaciones": a(11)},
                 {"texto": "Separar el mineral en fracciones", "afirmaciones": a(12)},
                 {"texto": "Medir cada fracción con un electrómetro", "afirmaciones": a(12)},
                 {"texto": "Seguir la fracción más radiactiva", "destacado": True, "afirmaciones": a(13)},
             ]},
            {"tipo": "imagen_comentada", "titulo": "En el laboratorio", "imagen": "I2", "afirmaciones": a(16),
             "notas": "",
             "llamadas": [
                 {"x": 0.32, "y": 0.42, "texto": "Pierre Curie", "afirmaciones": a(16)},
                 {"x": 0.7, "y": 0.4, "texto": "Marie Curie maneja el aparato", "afirmaciones": a(16)},
                 {"x": 0.52, "y": 0.72, "texto": "El aparato medía la radiactividad", "afirmaciones": a(16)},
             ]},
            {"tipo": "mito", "titulo": "¿Descubrió la radiactividad?", "afirmaciones": a(9, 10), "notas": "",
             "se_cree": {"texto": "Marie Curie descubrió la radiactividad.", "afirmaciones": a(9)},
             "se_sabe": {"texto": "La descubrió Becquerel en 1896; ella acuñó el término.", "afirmaciones": a(9, 10)}},
            {"tipo": "conexiones", "titulo": "Dos huecos de la tabla", "afirmaciones": a(15), "notas": ""},
            {"tipo": "resumen", "titulo": "Para recordar", "afirmaciones": a(3), "notas": "",
             "puntos": [
                 {"texto": "Nació en Varsovia en 1867.", "afirmaciones": a(1)},
                 {"texto": "Descubrió el polonio y el radio en 1898.", "afirmaciones": a(3)},
                 {"texto": "Ganó el Nobel en 1903 y en 1911.", "afirmaciones": a(5, 6)},
                 {"texto": "La radiactividad la descubrió Becquerel.", "afirmaciones": a(9)},
                 {"texto": "El polonio debe su nombre a Polonia.", "afirmaciones": a(4)},
             ]},
        ],
        "imagenes": [],
    }
    preguntas = [
        ("¿En qué ciudad nació Marie Curie?", ["París", "Cracovia", "Varsovia", "Viena"], 2, "facil", a(1), 3),
        ("¿Qué dos elementos descubrió Marie Curie con Pierre Curie en 1898?", ["Polonio y radio", "Uranio y torio", "Radio y radón", "Helio y neón"], 0, "facil", a(3), 2),
        ("¿Quién descubrió la radiactividad en 1896, antes de los trabajos de Marie Curie?", ["Wilhelm Röntgen", "Henri Becquerel", "Pierre Curie", "Ernest Rutherford"], 1, "media", a(9), 7),
        ("¿De qué ciencia era el Nobel que Marie Curie recibió en solitario en 1911?", ["Física", "Medicina", "Química", "Biología"], 2, "media", a(6), 4),
        ("¿A qué debe su nombre el polonio, descubierto por Marie Curie?", ["A un mineral", "A Polonia", "A un río", "A su laboratorio"], 1, "media", a(4), 9),
        ("¿Qué mineral de uranio trataron los Curie para aislar el radio?", ["Bauxita", "Pirita", "Pechblenda", "Casiterita"], 2, "dificil", a(11), 5),
    ]
    return {"tema": tema, "dosier": dosier, "verificacion": verificacion, "grafo": grafo,
            "presentacion": presentacion, "preguntas": crear_preguntas(CURIE, preguntas),
            "imagenes": [
                ("I1", "File:Marie Curie c1920.jpg", "Marie Curie hacia 1920"),
                ("I2", "File:Pierre and Marie Curie.jpg", "Pierre y Marie Curie en su laboratorio"),
            ]}


def crear_preguntas(tema_id: str, lista: list[tuple[str, list[str], int, str, list[str], int]]) -> dict[str, Any]:
    return {"tema_id": tema_id, "preguntas": [
        {"id": f"{tema_id[:10]}-P{i}", "enunciado": enunciado, "opciones": opciones, "correcta": correcta,
         "explicacion": f"La respuesta es «{opciones[correcta]}». {AVISO}",
         "dificultad": dificultad, "afirmaciones": afirmaciones_, "diapositiva": diapositiva,
         "caduca": False, "retirada": False}
        for i, (enunciado, opciones, correcta, dificultad, afirmaciones_, diapositiva) in enumerate(lista, start=1)
    ]}


def escribir(ruta: Path, datos: Any) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--imagenes", action="store_true", help="descarga las imágenes de Commons")
    args = parser.parse_args()
    sys.path.insert(0, str(RAIZ / "src"))
    from cultura.commons import ImagenNoValida, descargar
    from cultura.repositorio import repositorio

    filas = ["id,titulo,pregunta,ambito,categoria,qid,sitelinks,origen,estado,motivo"]
    for contenido in (tema_tabla(), tema_curie()):
        tema = contenido["tema"]
        carpeta = DEMO / "temas" / tema["id"]
        filas.append(f"{tema['catalogo_id']},{tema['titulo']},{tema['pregunta']},{tema['ambito']},"
                     f"{tema['categoria']},{tema['qid']},0,demo,publicado,")
        imagenes = []
        for clave, titulo, alt in contenido["imagenes"]:
            archivo = f"medios/{clave.lower()}.jpg"
            metadatos_ruta = carpeta / "medios" / f"{clave.lower()}.json"
            if args.imagenes and not metadatos_ruta.exists():
                try:
                    metadatos = descargar(titulo, carpeta / archivo, repositorio())
                except ImagenNoValida as error:
                    print(f"Sin imagen {clave}: {error}")
                    continue
                escribir(metadatos_ruta, {"autor": metadatos.autor, "licencia": metadatos.licencia,
                                          "enlace": metadatos.enlace})
            if metadatos_ruta.exists():
                datos = json.loads(metadatos_ruta.read_text("utf-8"))
                imagenes.append({"clave": clave, "archivo": archivo, "alt": alt, **datos})
        contenido["presentacion"]["imagenes"] = imagenes
        claves = {i["clave"] for i in imagenes}
        for diapositiva in contenido["presentacion"]["diapositivas"]:
            for ficha in diapositiva.get("fichas", []):
                if ficha.get("imagen") not in claves:
                    ficha.pop("imagen", None)
        for paso in ("tema", "dosier", "verificacion", "grafo", "presentacion", "preguntas"):
            escribir(carpeta / f"{paso}.json", contenido[paso])
    (DEMO / "catalogo.csv").write_text("\n".join(filas) + "\n", encoding="utf-8")
    print(f"Escrito {DEMO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
