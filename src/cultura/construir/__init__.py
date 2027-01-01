"""Construcción del sitio estático en `sitio/` a partir de `datos/`.

Nadie edita a mano nada de `sitio/`: se borra y se genera entero en cada construcción.
"""

from __future__ import annotations

import shutil
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from cultura.config import Config
from cultura.construir.diapositivas_pptx import crear_pptx
from cultura.construir.svg import svg_grafico, svg_mapa
from cultura.construir.vista import VistaTema, crear_vista, tiene_destacado
from cultura.datos import TemaCargado, cargar_temas, leer_correcciones
from cultura.repositorio import repositorio
from cultura.validacion import Fallo, validar_tema

PAQUETE = Path(__file__).resolve().parents[1]
PLANTILLAS = PAQUETE / "plantillas"
ESTATICOS = PAQUETE / "estaticos"

# Archivos de terceros que se copian de node_modules (versiones fijas en package.json).
TERCEROS = {
    "reveal/reveal.js": "reveal.js/dist/reveal.js",
    "reveal/reveal.css": "reveal.js/dist/reveal.css",
    "reveal/LICENSE": "reveal.js/LICENSE",
    "minisearch/minisearch.js": "minisearch/dist/umd/index.js",
    "minisearch/LICENSE": "minisearch/LICENSE.txt",
    "three/three.module.js": "three/build/three.module.js",
    "three/three.core.js": "three/build/three.core.js",
    "three/OrbitControls.js": "three/examples/jsm/controls/OrbitControls.js",
    "three/LICENSE": "three/LICENSE",
}
FUENTES = {
    "Archivo Variable": ("@fontsource-variable/archivo", "archivo"),
    "Source Serif 4 Variable": ("@fontsource-variable/source-serif-4", "source-serif-4"),
}
SUBCONJUNTOS = ("latin", "latin-ext")


def crear_entorno() -> Environment:
    entorno = Environment(
        loader=FileSystemLoader(PLANTILLAS),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    entorno.globals.update(
        svg_mapa=svg_mapa, svg_grafico=svg_grafico, tiene_destacado=tiene_destacado,
        repositorio=repositorio,
    )
    entorno.filters["fecha_larga"] = fecha_larga
    return entorno


MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def fecha_larga(fecha: date) -> str:
    return f"{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"


def copiar_estaticos(carpeta_sitio: Path, carpeta_node: Path) -> None:
    destino = carpeta_sitio / "estaticos"
    shutil.copytree(ESTATICOS, destino, dirs_exist_ok=True)
    for relativa, origen in TERCEROS.items():
        ruta = carpeta_node / origen
        if not ruta.exists():
            raise ValueError(f"falta {ruta}: ejecuta `npm ci`")
        (destino / relativa).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ruta, destino / relativa)
    css = []
    for familia, (paquete, base) in FUENTES.items():
        for subconjunto in SUBCONJUNTOS:
            nombre = f"{base}-{subconjunto}-wght-normal.woff2"
            fuente = carpeta_node / paquete / "files" / nombre
            if not fuente.exists():
                raise ValueError(f"falta {fuente}: ejecuta `npm ci`")
            (destino / "fuentes").mkdir(parents=True, exist_ok=True)
            shutil.copy2(fuente, destino / "fuentes" / nombre)
            rango = "U+0000-00FF, U+0131, U+0152-0153, U+2000-206F, U+20AC, U+2122, U+2212"
            if subconjunto == "latin-ext":
                rango = "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+1E00-1EFF, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF"
            css.append(
                f"@font-face {{ font-family: '{familia}'; font-style: normal; font-display: swap; "
                f"font-weight: 100 900; src: url(./{nombre}) format('woff2-variations'); "
                f"unicode-range: {rango}; }}"
            )
        shutil.copy2(carpeta_node / paquete / "LICENSE", destino / "fuentes" / f"LICENSE-{base}")
    (destino / "fuentes" / "fuentes.css").write_text("\n".join(css) + "\n", encoding="utf-8")


def url_aviso_error(vista: VistaTema, url_tema: str) -> str:
    cuerpo = (
        f"Tema: {vista.id}\nPágina: {url_tema}\n\n"
        "¿En qué diapositiva está el error?\n\n¿Qué dice y qué debería decir?\n\n¿Qué fuente lo respalda?\n"
    )
    consulta = urllib.parse.urlencode(
        {"title": f"Error en {vista.id}", "body": cuerpo, "labels": "error"}
    )
    return f"https://github.com/{repositorio()}/issues/new?{consulta}"


def construir_tema(
    vista: VistaTema, cargado: TemaCargado, config: Config, entorno: Environment,
    carpeta_sitio: Path, base_url: str,
) -> Path:
    destino = carpeta_sitio / "temas" / vista.id
    destino.mkdir(parents=True, exist_ok=True)
    medios = cargado.carpeta / "medios"
    if medios.exists():
        shutil.copytree(medios, destino / "medios", dirs_exist_ok=True)
    url_tema = f"{base_url}temas/{vista.id}/"
    html = entorno.get_template("presentacion.html").render(
        v=vista,
        raiz="../../",
        total=vista.total_diapositivas,
        url_error=url_aviso_error(vista, url_tema),
    )
    (destino / "index.html").write_text(html, encoding="utf-8")
    crear_pptx(vista, config, cargado.carpeta, destino / vista.nombre_pptx, base_url)
    return destino


@dataclass(frozen=True)
class Construidos:
    vistas: list[VistaTema]
    temas: list[TemaCargado]


def temas_publicables(
    temas: Sequence[TemaCargado], config: Config, solo_tema: str | None
) -> tuple[list[TemaCargado], list[Fallo]]:
    """Temas completos y válidos. Con `solo_tema`, basta con que tenga presentación."""
    elegidos, fallos = [], []
    for cargado in temas:
        if solo_tema and cargado.id != solo_tema:
            continue
        hasta = "presentacion" if solo_tema else "preguntas"
        if not solo_tema and not cargado.presente("preguntas"):
            continue  # un tema a medias no se publica
        errores = validar_tema(cargado, config, list(temas), hasta)
        if errores:
            fallos += errores
        else:
            elegidos.append(cargado)
    return elegidos, fallos


def paginas_para_capturar(carpeta_sitio: Path, carpeta_datos: Path, crear: Any) -> list[Any]:
    """Portada (con el archivo), grafo y la página de cada test, si existen."""
    encargos = []
    for relativa, nombre in (("index.html", "portada"), ("grafo/index.html", "grafo")):
        if (carpeta_sitio / relativa).exists():
            encargos.append(crear(carpeta_sitio, relativa, nombre))
    for carpeta in sorted((carpeta_sitio / "tests").glob("*/")):
        encargos.append(crear(carpeta_sitio, f"tests/{carpeta.name}/index.html", f"test-{carpeta.name}"))
    return encargos


def construir_sitio(
    config: Config,
    carpeta_datos: Path,
    carpeta_sitio: Path,
    base_url: str,
    solo_tema: str | None,
    capturas: bool,
) -> int:
    if not base_url.endswith("/"):
        base_url += "/"
    temas = cargar_temas(carpeta_datos)
    elegidos, fallos = temas_publicables(temas, config, solo_tema)
    if fallos:
        for fallo in fallos:
            print(fallo)
        print(f"\n{len(fallos)} fallos: no se construye.")
        return 1
    if solo_tema and not elegidos:
        print(f"No existe el tema {solo_tema}")
        return 1
    if carpeta_sitio.exists() and not solo_tema:
        shutil.rmtree(carpeta_sitio)
    carpeta_sitio.mkdir(parents=True, exist_ok=True)
    copiar_estaticos(carpeta_sitio, config.raiz / "node_modules")
    entorno = crear_entorno()
    correcciones = leer_correcciones(carpeta_datos)
    vistas = []
    for cargado in elegidos:
        vista = crear_vista(cargado, config, temas, correcciones)
        construir_tema(vista, cargado, config, entorno, carpeta_sitio, base_url)
        vistas.append(vista)
        print(f"Construido {vista.id}")
    construidos = Construidos(vistas, elegidos)
    if not solo_tema:
        from cultura.construir.paginas import construir_paginas

        codigo = construir_paginas(construidos, config, carpeta_datos, carpeta_sitio, base_url, entorno)
        if codigo:
            return codigo
    if capturas:
        from cultura.construir.capturas import capturar, encargo_pagina, encargo_tema

        encargos = [encargo_tema(carpeta_sitio, v.id, v.total_diapositivas) for v in vistas]
        if not solo_tema:
            encargos += paginas_para_capturar(carpeta_sitio, carpeta_datos, encargo_pagina)
        rutas = capturar(encargos)
        print(f"{len(rutas)} capturas en {carpeta_sitio.parent / 'capturas'}")
    return 0
