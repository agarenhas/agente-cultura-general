"""¿Se puede llegar a las fuentes? (sección 14).

Un dominio es accesible si contesta con cualquier código HTTP, con o sin `www`.
Está bloqueado si falla al abrir el túnel del proxy o al resolver el nombre.
"""

from __future__ import annotations

import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

from cultura.config import Fuentes

AGENTE = "cultura-general/0.1 (comprobación de red)"
Estado = Literal["accesible", "bloqueado", "error"]


@dataclass(frozen=True)
class Prueba:
    dominio: str
    estado: Estado
    detalle: str


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """Una redirección ya es una respuesta HTTP: no se sigue a otro dominio."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_ABRIDOR = urllib.request.build_opener(_SinRedirecciones)


def probar_url(url: str, tiempo: float = 15.0) -> tuple[Estado, str]:
    peticion = urllib.request.Request(url, method="HEAD", headers={"User-Agent": AGENTE})
    try:
        with _ABRIDOR.open(peticion, timeout=tiempo) as respuesta:
            return "accesible", f"HTTP {respuesta.status}"
    except urllib.error.HTTPError as error:
        return "accesible", f"HTTP {error.code}"
    except urllib.error.URLError as error:
        motivo = error.reason
        texto = str(motivo)
        if "Tunnel connection failed" in texto or isinstance(motivo, socket.gaierror):
            return "bloqueado", texto
        if isinstance(motivo, ssl.SSLError):
            return "error", f"TLS: {texto}"
        return "error", texto
    except (TimeoutError, OSError) as error:
        return "error", str(error) or type(error).__name__


def probar_dominio(
    dominio: str, probar: Callable[[str], tuple[Estado, str]] = probar_url
) -> Prueba:
    """Prueba el dominio sin y con `www`; vale con que conteste uno."""
    resultados = []
    for variante in (dominio, f"www.{dominio}"):
        estado, detalle = probar(f"https://{variante}/")
        if estado == "accesible":
            return Prueba(dominio, estado, f"{variante}: {detalle}")
        resultados.append((estado, f"{variante}: {detalle}"))
    estado = "bloqueado" if all(e == "bloqueado" for e, _ in resultados) else "error"
    return Prueba(dominio, estado, " | ".join(d for _, d in resultados))


def dominios_a_probar(fuentes: Fuentes, todos: bool) -> list[str]:
    """La lista entera o una muestra fija que incluye Wikimedia y cada nivel."""
    por_nivel = {n: nivel.dominios for n, nivel in sorted(fuentes.niveles.items())}
    if todos:
        return [d for dominios in por_nivel.values() for d in dominios]
    muestra = [d for d in por_nivel.get(4, []) if d.startswith("wiki")]
    for nivel in (1, 2, 3):
        muestra += por_nivel.get(nivel, [])[:2]
    return list(dict.fromkeys(muestra))


def comprobar(
    dominios: Sequence[str], probar: Callable[[str], tuple[Estado, str]] = probar_url
) -> list[Prueba]:
    with ThreadPoolExecutor(max_workers=12) as grupo:
        return list(grupo.map(lambda d: probar_dominio(d, probar), dominios))
