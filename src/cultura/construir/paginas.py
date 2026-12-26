"""Páginas del sitio que no son temas: tests (fase 3); portada, archivo y novedades (fase 4)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment

from cultura.config import Config
from cultura.construir.tests_web import construir_test
from cultura.datos import leer_tests

if TYPE_CHECKING:
    from cultura.construir import Construidos


def construir_paginas(
    construidos: Construidos, config: Config, carpeta_datos: Path, carpeta_sitio: Path,
    base_url: str, entorno: Environment,
) -> int:
    for test in leer_tests(carpeta_datos):
        if construir_test(test, construidos.temas, config, entorno, carpeta_sitio):
            print(f"Construido el test {test.id}")
    return 0
