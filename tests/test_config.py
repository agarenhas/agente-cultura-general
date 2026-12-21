"""Comprueba que los archivos de configuración son coherentes entre sí."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).parents[1]


def leer_yaml(nombre: str) -> dict[str, Any]:
    contenido = yaml.safe_load((RAIZ / "config" / nombre).read_text(encoding="utf-8"))
    assert isinstance(contenido, dict)
    return contenido


def luminancia(color: str) -> float:
    canales = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    rojo, verde, azul = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales
    )
    return 0.2126 * rojo + 0.7152 * verde + 0.0722 * azul


def test_dominios_permitidos_coincide_con_fuentes() -> None:
    niveles = leer_yaml("fuentes.yaml")["niveles"].values()
    esperados = [d for nivel in niveles for d in nivel["dominios"]]
    assert len(esperados) == len(set(esperados))
    lineas = (RAIZ / "config" / "dominios_permitidos.txt").read_text(encoding="utf-8").split()
    assert lineas == [linea for d in esperados for linea in (d, f"*.{d}")]


def test_hay_un_color_por_categoria_y_se_lee_en_blanco() -> None:
    salas: dict[str, str] = leer_yaml("diseno.yaml")["colores"]["salas"]
    assert set(salas) == set(leer_yaml("sistema.yaml")["temas"]["categorias"])
    for sala, color in salas.items():
        contraste = 1.05 / (luminancia(color) + 0.05)
        assert contraste >= 4.5, (sala, round(contraste, 2))


@pytest.mark.parametrize("ruta", sorted((RAIZ / ".claude").rglob("*.md")), ids=lambda r: r.stem)
def test_cabeceras_de_agentes_y_skills(ruta: Path) -> None:
    texto = ruta.read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    cabecera = yaml.safe_load(texto.split("---\n", 2)[1])
    nombre = ruta.parent.name if ruta.name == "SKILL.md" else ruta.stem
    assert cabecera["name"] == nombre
    assert cabecera["description"]


def test_la_direccion_de_envio_es_de_google_o_esta_vacia() -> None:
    url: str = leer_yaml("sistema.yaml")["resultados"]["url_envio"]
    assert url == "" or re.fullmatch(r"https://script\.google\.com/macros/s/[\w-]+/exec", url)


def test_no_hay_correos_en_el_repositorio() -> None:
    """El repositorio es público: una dirección de correo aquí la ve cualquiera."""
    patron = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")
    ignorados = {".git", ".venv", "node_modules", "sitio", "capturas"}
    permitidos = ("@ejemplo.org",)
    for ruta in RAIZ.rglob("*"):
        if not ruta.is_file() or ignorados & set(ruta.relative_to(RAIZ).parts):
            continue
        if ruta.suffix not in {".md", ".yaml", ".yml", ".json", ".jsonl", ".csv", ".py", ".gs"}:
            continue
        hallados = patron.findall(ruta.read_text(encoding="utf-8"))
        assert all(correo.endswith(permitidos) for correo in hallados), (ruta, hallados)
