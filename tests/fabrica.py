"""Datos de prueba: un tema completo y válido que cada prueba estropea a su manera."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

TEMA_ID = "2026-12-22-tema-de-prueba"
FECHA = "2026-12-22"

ONTOLOGIA_BASE = Path(__file__).resolve().parents[1] / "datos" / "ontologia.json"


def fuente(url: str, editor: str, nivel: int) -> dict[str, Any]:
    return {
        "url": url,
        "titulo": "Página de prueba",
        "editor": editor,
        "nivel": nivel,
        "consultada": FECHA,
        "apoyo": "Resumen propio y breve de lo que dice la página.",
    }


def afirmacion(numero: int, tipo: str = "hecho") -> dict[str, Any]:
    datos: dict[str, Any] = {
        "id": f"A{numero:02d}",
        "texto": f"Afirmación número {numero}.",
        "tipo": tipo,
        "nucleo": numero <= 8,
        "caduca": False,
        "fuentes": [
            fuente(f"https://www.ine.es/pagina{numero}", "INE", 1),
            fuente(f"https://www.britannica.com/art/{numero}", "Encyclopaedia Britannica", 2),
        ],
    }
    if tipo == "cifra":
        datos["cifra"] = {"valor": 42, "unidad": "metros", "anio": 2024}
    return datos


def tema(
    tema_id: str = TEMA_ID,
    numero: int = 1,
    qid: str = "Q1",
    catalogo_id: str = "espana-historia-001",
) -> dict[str, Any]:
    return {
        "id": tema_id,
        "numero": numero,
        "fecha": tema_id[:10],
        "catalogo_id": catalogo_id,
        "titulo": "Tema de prueba",
        "pregunta": "¿Cómo funciona la prueba?",
        "qid": qid,
        "ambito": "espana",
        "categoria": "historia",
        "prob_ambito": 0.35,
        "prob_categoria": 0.18,
        "semilla": 123,
        "version_pesos": "abcd1234",
    }


def dosier(tema_id: str = TEMA_ID) -> dict[str, Any]:
    return {
        "tema_id": tema_id,
        "pregunta_guia": "¿Cómo funciona la prueba?",
        "polemico": False,
        "afirmaciones": [afirmacion(i, "cifra" if i == 5 else "hecho") for i in range(1, 13)],
        "posturas": [],
        "dudas": [],
        "dominios_que_faltan": [],
    }


def verificacion(tema_id: str = TEMA_ID) -> dict[str, Any]:
    return {
        "tema_id": tema_id,
        "rehacer": False,
        "motivo_rehacer": None,
        "polemico": False,
        "afirmaciones": [
            {
                "id": f"A{i:02d}",
                "veredicto": "confirmada",
                "texto_final": f"Afirmación número {i}.",
                "paginas_abiertas": [f"https://www.ine.es/pagina{i}"],
                "fuentes_nuevas": [],
                "motivo": None,
            }
            for i in range(1, 13)
        ],
        "neutralidad": {"veredicto": "correcta", "notas": []},
    }


def grafo(tema_id: str = TEMA_ID) -> dict[str, Any]:
    return {
        "tema_id": tema_id,
        "entidades": [
            {"clave": "E01", "qid": "Q100", "nombre": "Segovia", "tipo": "lugar"},
            {"clave": "E02", "qid": "Q200", "nombre": "Acueducto", "tipo": "obra"},
        ],
        "relaciones": [{"origen": "E02", "tipo": "situado_en", "destino": "E01", "afirmacion": "A01"}],
        "conexiones": [],
    }


NOTAS = (
    "Esta explicación acompaña a la diapositiva y cuenta con calma lo que en ella aparece "
    "resumido, con frases completas y sencillas, para que cualquiera pueda seguir el hilo "
    "sin conocer el tema de antemano."
)


def presentacion(tema_id: str = TEMA_ID) -> dict[str, Any]:
    return {
        "tema_id": tema_id,
        "diapositivas": [
            {
                "tipo": "portada",
                "titulo": "Un tema de prueba",
                "gancho": "Para comprobar.",
                "imagen": "I1",
                "notas": "",
                "afirmaciones": ["A01"],
            },
            {
                "tipo": "contexto",
                "titulo": "Para situarse",
                "notas": NOTAS,
                "afirmaciones": ["A01"],
                "que_es": {"texto": "Un lugar de prueba.", "afirmaciones": ["A01"]},
                "donde_y_cuando": {"texto": "En Segovia, desde el siglo I.", "afirmaciones": ["A08"]},
                "por_que_importa": {"texto": "Sirve para comprobar.", "afirmaciones": ["A02"]},
            },
            {
                "tipo": "idea_clave",
                "titulo": "La idea",
                "notas": NOTAS,
                "afirmaciones": ["A01"],
                "frases": [{"texto": f"Frase {i}.", "afirmaciones": [f"A0{i}"]} for i in (1, 2, 3)],
            },
            {
                "tipo": "cronologia",
                "titulo": "Fechas",
                "notas": NOTAS,
                "afirmaciones": ["A03"],
                "hitos": [
                    {"cuando": str(1900 + i), "que": f"Hito {i}", "afirmaciones": ["A03"]}
                    for i in range(4)
                ],
            },
            {
                "tipo": "cifras",
                "titulo": "Números",
                "notas": NOTAS,
                "afirmaciones": ["A05"],
                "cifras": [
                    {
                        "valor": "42",
                        "unidad": "m",
                        "contexto": "de alto",
                        "afirmaciones": ["A05"],
                        "destacado": True,
                    },
                    {"valor": "7", "contexto": "arcos", "afirmaciones": ["A06"]},
                ],
            },
            {
                "tipo": "proceso",
                "titulo": "Pasos",
                "notas": NOTAS,
                "afirmaciones": ["A07"],
                "pasos": [{"texto": f"Paso {i}", "afirmaciones": ["A07"]} for i in range(3)],
            },
            {
                "tipo": "mapa",
                "titulo": "Dónde",
                "notas": NOTAS,
                "afirmaciones": ["A08"],
                "region": "espana",
                "lugares": [
                    {"nombre": "Segovia", "lat": 40.95, "lon": -4.12, "afirmaciones": ["A08"]}
                ],
            },
            {
                "tipo": "foto",
                "titulo": "Así se ve",
                "notas": NOTAS,
                "afirmaciones": ["A08"],
                "imagen": "I2",
                "texto": {"texto": "El acueducto cruza la ciudad.", "afirmaciones": ["A08"]},
            },
            {
                "tipo": "imagen_comentada",
                "titulo": "En detalle",
                "notas": NOTAS,
                "afirmaciones": ["A05"],
                "imagen": "I3",
                "llamadas": [{"x": 0.5, "y": 0.5, "texto": "Los arcos.", "afirmaciones": ["A06"]}],
            },
            {
                "tipo": "fichas",
                "titulo": "Quiénes",
                "notas": NOTAS,
                "afirmaciones": ["A02"],
                "fichas": [
                    {"nombre": "Uno", "texto": "Lo mandó hacer.", "imagen": "I4", "afirmaciones": ["A02"]},
                    {"nombre": "Otro", "texto": "Lo reformó.", "afirmaciones": ["A04"]},
                ],
            },
            {
                "tipo": "resumen",
                "titulo": "Para recordar",
                "notas": NOTAS,
                "afirmaciones": ["A01"],
                "puntos": [{"texto": f"Punto {i}.", "afirmaciones": ["A09"]} for i in range(5)],
            },
        ],
        "imagenes": [
            {
                "clave": f"I{i}",
                "archivo": f"medios/i{i}.jpg",
                "alt": f"Una imagen de prueba {i}",
                "autor": "Autora de prueba",
                "licencia": "CC BY-SA 4.0",
                "enlace": f"https://commons.wikimedia.org/wiki/File:Prueba{i}.jpg",
            }
            for i in range(1, 5)
        ],
    }


def preguntas(tema_id: str = TEMA_ID) -> dict[str, Any]:
    enunciados = [
        "¿En qué siglo se levantó el acueducto de la prueba?",
        "¿Qué material forma la muralla de la ciudad de ejemplo?",
        "¿Quién mandó reformar el alcázar ficticio?",
        "¿Cuántas torres tiene la catedral imaginaria?",
        "¿Qué río cruza el valle inventado para este caso?",
        "¿Cómo se llama la sierra que cierra el horizonte del ensayo?",
    ]
    return {
        "tema_id": tema_id,
        "preguntas": [
            {
                "id": f"{tema_id[:10]}-P{i + 1}",
                "enunciado": enunciado,
                "opciones": ["Opción larga uno", "Dos", "Tres", "Cuatro"],
                "correcta": 1 + i % 3,
                "explicacion": "Porque sí.",
                "dificultad": "media",
                "afirmaciones": ["A01"],
                "diapositiva": 3,
                "caduca": False,
                "retirada": False,
            }
            for i, enunciado in enumerate(enunciados)
        ],
    }


def escribir_tema(
    carpeta_datos: Path, tema_id: str = TEMA_ID, hasta: str = "preguntas", **cambios: Any
) -> Path:
    """Escribe un tema completo; `cambios` sustituye archivos enteros por nombre de paso."""
    carpeta = carpeta_datos / "temas" / tema_id
    (carpeta / "medios").mkdir(parents=True, exist_ok=True)
    if not (carpeta_datos / "ontologia.json").exists():
        shutil.copy(ONTOLOGIA_BASE, carpeta_datos / "ontologia.json")
    for numero in range(1, 5):
        Image.new("RGB", (64, 36), (138, 43, 29)).save(carpeta / "medios" / f"i{numero}.jpg", "JPEG")
    fabricas = {
        "tema": lambda: tema(tema_id),
        "dosier": lambda: dosier(tema_id),
        "verificacion": lambda: verificacion(tema_id),
        "grafo": lambda: grafo(tema_id),
        "presentacion": lambda: presentacion(tema_id),
        "preguntas": lambda: preguntas(tema_id),
    }
    for paso, fabrica in fabricas.items():
        contenido = copy.deepcopy(cambios.get(paso) or fabrica())
        (carpeta / f"{paso}.json").write_text(json.dumps(contenido, ensure_ascii=False), "utf-8")
        if paso == hasta:
            break
    return carpeta
