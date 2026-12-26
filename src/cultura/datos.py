"""Lectura y escritura de `datos/`. Toda la entrada y salida de archivos de datos pasa por aquí."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ValidationError

from cultura.modelos import (
    Auditoria,
    Correccion,
    Dosier,
    Grafo,
    Ontologia,
    Preguntas,
    Presentacion,
    Tema,
    TestPublicado,
    Verificacion,
)

COLUMNAS_CATALOGO = [
    "id",
    "titulo",
    "pregunta",
    "ambito",
    "categoria",
    "qid",
    "sitelinks",
    "origen",
    "estado",
    "motivo",
]
ESTADOS_CATALOGO = ("pendiente", "publicado", "descartado")

# Orden de los pasos de un tema: cada archivo depende de los anteriores.
PASOS: dict[str, type[BaseModel]] = {
    "tema": Tema,
    "dosier": Dosier,
    "verificacion": Verificacion,
    "grafo": Grafo,
    "presentacion": Presentacion,
    "preguntas": Preguntas,
}


def quitar_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y con los espacios simplificados."""
    return re.sub(r"\s+", " ", quitar_tildes(texto).casefold()).strip()


def crear_slug(titulo: str, max_caracteres: int = 60) -> str:
    """Resumen del título en minúsculas, sin tildes y con guiones."""
    palabras = re.findall(r"[a-z0-9]+", quitar_tildes(titulo).lower())
    slug = ""
    for palabra in palabras:
        candidato = f"{slug}-{palabra}" if slug else palabra
        if len(candidato) > max_caracteres:
            break
        slug = candidato
    return slug or "tema"


@dataclass
class FilaCatalogo:
    id: str
    titulo: str
    pregunta: str
    ambito: str
    categoria: str
    qid: str
    sitelinks: str
    origen: str
    estado: str
    motivo: str


def leer_catalogo(ruta: Path) -> list[FilaCatalogo]:
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames != COLUMNAS_CATALOGO:
            raise ValueError(f"{ruta}: las columnas deben ser {', '.join(COLUMNAS_CATALOGO)}")
        return [FilaCatalogo(**{c: (fila[c] or "") for c in COLUMNAS_CATALOGO}) for fila in lector]


def escribir_catalogo(ruta: Path, filas: list[FilaCatalogo]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_CATALOGO, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow(vars(fila))


def escribir_json(ruta: Path, modelo: BaseModel) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = modelo.model_dump(mode="json", exclude_none=False)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@dataclass
class TemaCargado:
    """Los archivos de un tema. Los que faltan o no se pueden leer quedan en None."""

    carpeta: Path
    tema: Tema | None = None
    dosier: Dosier | None = None
    verificacion: Verificacion | None = None
    grafo: Grafo | None = None
    presentacion: Presentacion | None = None
    preguntas: Preguntas | None = None
    errores_formato: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.carpeta.name

    def presente(self, paso: str) -> bool:
        return (self.carpeta / f"{paso}.json").exists()


def leer_modelo[M: BaseModel](ruta: Path, modelo: type[M]) -> M:
    return modelo.model_validate_json(ruta.read_bytes())


def describir_error_validacion(error: ValidationError) -> list[str]:
    mensajes = []
    for detalle in error.errors():
        lugar = ".".join(str(parte) for parte in detalle["loc"]) or "(raíz)"
        mensajes.append(f"{lugar}: {detalle['msg']}")
    return mensajes


def cargar_tema(carpeta: Path) -> TemaCargado:
    cargado = TemaCargado(carpeta=carpeta)
    for paso, modelo in PASOS.items():
        ruta = carpeta / f"{paso}.json"
        if not ruta.exists():
            continue
        try:
            setattr(cargado, paso, leer_modelo(ruta, modelo))
        except ValidationError as error:
            for mensaje in describir_error_validacion(error):
                cargado.errores_formato.append(f"{paso}.json {mensaje}")
        except (OSError, ValueError) as error:
            cargado.errores_formato.append(f"{paso}.json: {error}")
    return cargado


def leer_ontologia(carpeta_datos: Path) -> Ontologia:
    """datos/ontologia.json; si no se puede leer, ValueError con el motivo."""
    ruta = carpeta_datos / "ontologia.json"
    if not ruta.exists():
        raise ValueError("falta ontologia.json")
    try:
        return leer_modelo(ruta, Ontologia)
    except ValidationError as error:
        raise ValueError("; ".join(describir_error_validacion(error))) from error


def ontologia_o_vacia(carpeta_datos: Path) -> Ontologia:
    """Para construir sin temas todavía: sin ontologia.json, una vacía."""
    if not (carpeta_datos / "ontologia.json").exists():
        return Ontologia(clases=[], relaciones=[])
    return leer_ontologia(carpeta_datos)


def cargar_temas(carpeta_datos: Path) -> list[TemaCargado]:
    """Todos los temas, ordenados por id (que empieza por la fecha)."""
    carpeta_temas = carpeta_datos / "temas"
    if not carpeta_temas.exists():
        return []
    return [cargar_tema(c) for c in sorted(carpeta_temas.iterdir()) if c.is_dir()]


def leer_jsonl[M: BaseModel](ruta: Path, modelo: type[M]) -> list[M]:
    if not ruta.exists():
        return []
    elementos = []
    for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), start=1):
        if not linea.strip():
            continue
        try:
            elementos.append(modelo.model_validate_json(linea))
        except ValidationError as error:
            detalle = "; ".join(describir_error_validacion(error))
            raise ValueError(f"{ruta.name}, línea {numero}: {detalle}") from error
    return elementos


def anadir_jsonl(ruta: Path, modelo: BaseModel) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    linea = json.dumps(modelo.model_dump(mode="json"), ensure_ascii=False)
    with ruta.open("a", encoding="utf-8") as archivo:
        archivo.write(linea + "\n")


def leer_tests(carpeta_datos: Path) -> list[TestPublicado]:
    return leer_jsonl(carpeta_datos / "tests.jsonl", TestPublicado)


def leer_correcciones(carpeta_datos: Path) -> list[Correccion]:
    return leer_jsonl(carpeta_datos / "correcciones.jsonl", Correccion)


def leer_auditorias(carpeta_datos: Path) -> list[Auditoria]:
    return leer_jsonl(carpeta_datos / "auditorias.jsonl", Auditoria)
