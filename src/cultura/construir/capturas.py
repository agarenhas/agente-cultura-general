"""Capturas de escritorio y de móvil para revisar a ojo lo construido (sección 14).

Las hace `herramientas/capturas.mjs` con Playwright y Chromium, con las
animaciones apagadas para ver el estado final. Una por diapositiva en
escritorio (1600 × 960) y en móvil (390 × 844), y la página entera para las
demás. Si una página da errores de JavaScript, la orden falla.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from cultura.config import RAIZ

SCRIPT = RAIZ / "herramientas" / "capturas.mjs"


@dataclass(frozen=True)
class Encargo:
    tipo: str  # "presentacion" o "pagina"
    url: str  # relativa a `raiz`; el script la sirve por HTTP
    carpeta: str
    raiz: str
    total: int = 1


def encargo_tema(carpeta_sitio: Path, tema_id: str, total: int) -> Encargo:
    pagina = f"temas/{tema_id}/index.html"
    return Encargo(
        "presentacion", pagina, str(carpeta_sitio.parent / "capturas" / tema_id),
        str(carpeta_sitio.resolve()), total,
    )


def encargo_pagina(carpeta_sitio: Path, relativa: str, nombre: str, consulta: str = "") -> Encargo:
    return Encargo(
        "pagina", relativa + consulta, str(carpeta_sitio.parent / "capturas" / nombre),
        str(carpeta_sitio.resolve()),
    )


def capturar(encargos: list[Encargo]) -> list[Path]:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as archivo:
        json.dump([asdict(e) for e in encargos], archivo)
    resultado = subprocess.run(
        ["node", str(SCRIPT), archivo.name], capture_output=True, text=True, timeout=600, check=False
    )
    Path(archivo.name).unlink()
    if resultado.returncode != 0:
        raise ValueError(f"las capturas fallan:\n{resultado.stderr.strip()}")
    return sorted(p for e in encargos for p in Path(e.carpeta).glob("*.png"))
