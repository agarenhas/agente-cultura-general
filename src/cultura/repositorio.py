"""Dirección del repositorio en GitHub, para enlaces e identificación."""

from __future__ import annotations

import os
import re
import subprocess

from cultura.config import RAIZ

POR_DEFECTO = "agarenhas/agente-cultura-general"


def repositorio() -> str:
    """`dueño/nombre`: de GitHub Actions si está, si no del remoto de git."""
    if desde_actions := os.environ.get("GITHUB_REPOSITORY"):
        return desde_actions
    try:
        url = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=RAIZ, capture_output=True, text=True, check=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return POR_DEFECTO
    coincidencia = re.search(r"([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
    return f"{coincidencia[1]}/{coincidencia[2]}" if coincidencia else POR_DEFECTO
