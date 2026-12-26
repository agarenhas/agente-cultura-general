"""Portada, archivo, tests y novedades. Se completa en las fases 3 y 4."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment

from cultura.config import Config

if TYPE_CHECKING:
    from cultura.construir import Construidos


def construir_paginas(
    construidos: Construidos, config: Config, carpeta_datos: Path, carpeta_sitio: Path,
    base_url: str, entorno: Environment,
) -> int:
    return 0
