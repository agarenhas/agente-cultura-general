"""Descarga de imágenes de Wikimedia Commons con su autoría y licencia (sección 9).

- Se identifica con un User-Agent que incluye la dirección del repositorio.
- Pide la miniatura estándar de 1280 px; Commons rechaza los anchos no estándar.
- Lee autor y licencia de `extmetadata`; si falta alguno, la imagen no vale.
- Guarda un JPEG de 250 KB como máximo. Si Commons responde 429, respeta Retry-After.
"""

from __future__ import annotations

import html
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from cultura.validacion import MAX_BYTES_IMAGEN, PATRON_LICENCIA

API = "https://commons.wikimedia.org/w/api.php"
ANCHO = 1280
INTENTOS = 3


class ImagenNoValida(ValueError):
    """La imagen no tiene autor o licencia admitida, o Commons no la sirve."""


@dataclass(frozen=True)
class MetadatosImagen:
    titulo: str
    url_miniatura: str
    autor: str
    licencia: str
    enlace: str
    descripcion: str


def agente(repositorio: str) -> str:
    return f"cultura-general/0.1 (https://github.com/{repositorio}; proyecto educativo)"


def quitar_html(texto: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texto))).strip()


def normalizar_licencia(corta: str) -> str | None:
    """Convierte el nombre de Commons en el que admite V09, o None si no vale."""
    texto = corta.strip()
    if texto.lower() in {"public domain", "pd", "dominio público"} or texto.lower().startswith("pd-"):
        return "Dominio público"
    texto = re.sub(r"^CC-", "CC ", texto.replace("CC-BY", "CC BY"))
    texto = texto.replace("CC0 1.0 Universal", "CC0").replace("CC ZERO", "CC0")
    return texto if PATRON_LICENCIA.match(texto) else None


def leer_metadatos(respuesta: dict[str, object]) -> MetadatosImagen:
    paginas = respuesta.get("query", {}).get("pages", {})  # type: ignore[attr-defined]
    pagina: dict[str, Any] = next(iter(paginas.values()), {})
    if "imageinfo" not in pagina:
        raise ImagenNoValida(f"Commons no tiene {pagina.get('title', 'esa imagen')}")
    info = pagina["imageinfo"][0]
    meta = info.get("extmetadata", {})
    autor = quitar_html(meta.get("Artist", {}).get("value", ""))
    corta = meta.get("LicenseShortName", {}).get("value", "")
    licencia = normalizar_licencia(quitar_html(corta))
    if not autor:
        raise ImagenNoValida(f"{pagina['title']}: falta el autor; busca otra imagen")
    if licencia is None:
        raise ImagenNoValida(f"{pagina['title']}: licencia no admitida «{corta}»")
    return MetadatosImagen(
        titulo=pagina["title"],
        url_miniatura=info.get("thumburl") or info["url"],
        autor=autor[:160],
        licencia=licencia,
        enlace=info["descriptionurl"],
        descripcion=quitar_html(meta.get("ImageDescription", {}).get("value", ""))[:300],
    )


def _abrir(url: str, repositorio: str) -> bytes:
    peticion = urllib.request.Request(url, headers={"User-Agent": agente(repositorio)})
    for intento in range(INTENTOS):
        try:
            with urllib.request.urlopen(peticion, timeout=60) as respuesta:
                datos: bytes = respuesta.read()
                return datos
        except urllib.error.HTTPError as error:
            if error.code != 429 or intento == INTENTOS - 1:
                raise ImagenNoValida(f"Commons responde {error.code}; usa un mapa o un diagrama") from error
            espera = int(error.headers.get("Retry-After", "5") or 5)
            time.sleep(min(espera, 120))
    raise ImagenNoValida("Commons no responde")


def consultar(titulo: str, repositorio: str) -> MetadatosImagen:
    if not titulo.startswith("File:"):
        titulo = f"File:{titulo}"
    parametros = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": titulo,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": ANCHO,
            "format": "json",
        }
    )
    return leer_metadatos(json.loads(_abrir(f"{API}?{parametros}", repositorio)))


def reducir_jpeg(contenido: bytes, maximo: int = MAX_BYTES_IMAGEN, ancho: int = ANCHO) -> bytes:
    """JPEG de `ancho` px como mucho que no pase de `maximo` bytes."""
    imagen = Image.open(io.BytesIO(contenido)).convert("RGB")
    if imagen.width > ancho:
        imagen = imagen.resize((ancho, round(imagen.height * ancho / imagen.width)), Image.Resampling.LANCZOS)
    while True:
        for calidad in (85, 78, 70, 62, 55):
            salida = io.BytesIO()
            imagen.save(salida, "JPEG", quality=calidad, optimize=True, progressive=True)
            if salida.tell() <= maximo:
                return salida.getvalue()
        imagen = imagen.resize((round(imagen.width * 0.8), round(imagen.height * 0.8)), Image.Resampling.LANCZOS)


def descargar(titulo: str, destino: Path, repositorio: str) -> MetadatosImagen:
    metadatos = consultar(titulo, repositorio)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(reducir_jpeg(_abrir(metadatos.url_miniatura, repositorio)))
    return metadatos
