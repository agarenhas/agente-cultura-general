"""Construcción del sitio. Se completa en la fase 2."""

from __future__ import annotations

from pathlib import Path

from cultura.config import Config


def construir_sitio(
    config: Config,
    carpeta_datos: Path,
    carpeta_sitio: Path,
    base_url: str,
    solo_tema: str | None,
    capturas: bool,
) -> int:
    raise ValueError("la construcción del sitio todavía no está hecha")
