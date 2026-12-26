"""Mapas a partir de los TopoJSON de `world-atlas` y `es-atlas`.

Se dibujan en Python para que la web (SVG) y el PPTX (PNG con las etiquetas
como texto editable) salgan iguales. La proyección es equirrectangular con el
eje x corregido por el coseno de la latitud central: deforma poco en regiones
del tamaño de un país o de Europa, que es para lo que se usa. Para el mundo
entero se usa Equal Earth (Šavrič, Patterson y Jenny, 2018).

España lleva Canarias en un recuadro abajo a la izquierda, como en los mapas
del IGN.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

Punto = tuple[float, float]
Anillo = list[Punto]

CARPETA_NODE = Path(__file__).resolve().parents[3] / "node_modules"

TIERRA = "#E3E6EA"
TIERRA_VECINA = "#EFF1F3"
BORDE = "#FFFFFF"
MAR = "#FFFFFF"
RECUADRO = "#B9BFC7"

# Caja de cada región: (lon_min, lat_min, lon_max, lat_max)
CAJAS: dict[str, tuple[float, float, float, float]] = {
    "europa": (-24.0, 34.0, 42.0, 71.0),
    "espana": (-9.6, 35.0, 4.6, 44.0),
}
CAJA_CANARIAS = (-18.3, 27.5, -13.3, 29.5)


# ---------------------------------------------------------------------------
# TopoJSON
# ---------------------------------------------------------------------------


@lru_cache(maxsize=8)
def leer_topojson(ruta: Path) -> dict[str, Any]:
    datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    return datos


def decodificar_arcos(topologia: dict[str, Any]) -> list[list[Punto]]:
    escala = topologia.get("transform", {}).get("scale", [1, 1])
    traslado = topologia.get("transform", {}).get("translate", [0, 0])
    cuantizado = "transform" in topologia
    arcos = []
    for arco in topologia["arcs"]:
        x = y = 0.0
        puntos = []
        for dx, dy in arco:
            if cuantizado:
                x += dx
                y += dy
                puntos.append((x * escala[0] + traslado[0], y * escala[1] + traslado[1]))
            else:
                puntos.append((float(dx), float(dy)))
        arcos.append(puntos)
    return arcos


def _anillo(indices: Sequence[int], arcos: list[list[Punto]]) -> Anillo:
    puntos: Anillo = []
    for indice in indices:
        arco = arcos[indice] if indice >= 0 else arcos[~indice][::-1]
        puntos.extend(arco[1:] if puntos else arco)
    return puntos


@dataclass(frozen=True)
class Forma:
    nombre: str
    poligonos: list[list[Anillo]]  # cada polígono: anillo exterior y huecos


def formas(ruta: Path, objeto: str) -> list[Forma]:
    topologia = leer_topojson(ruta)
    arcos = decodificar_arcos(topologia)
    resultado = []
    for geometria in topologia["objects"][objeto]["geometries"]:
        tipo = geometria.get("type")
        if tipo == "Polygon":
            poligonos = [geometria["arcs"]]
        elif tipo == "MultiPolygon":
            poligonos = geometria["arcs"]
        else:
            continue
        nombre = (geometria.get("properties") or {}).get("name", "")
        resultado.append(
            Forma(nombre, [[_anillo(anillo, arcos) for anillo in poligono] for poligono in poligonos])
        )
    return resultado


# ---------------------------------------------------------------------------
# Proyecciones
# ---------------------------------------------------------------------------

Proyeccion = Callable[[float, float], Punto]


def equal_earth(lon: float, lat: float) -> Punto:
    a1, a2, a3, a4 = 1.340264, -0.081106, 0.000893, 0.003796
    m = math.sqrt(3) / 2
    theta = math.asin(m * math.sin(math.radians(lat)))
    t2 = theta * theta
    t6 = t2 * t2 * t2
    x = math.radians(lon) * math.cos(theta) / (m * (a1 + 3 * a2 * t2 + t6 * (7 * a3 + 9 * a4 * t2)))
    y = theta * (a1 + a2 * t2 + t6 * (a3 + a4 * t2))
    return x, -y


def equirrectangular(lat_central: float) -> Proyeccion:
    factor = math.cos(math.radians(lat_central))
    return lambda lon, lat: (lon * factor, -lat)


@dataclass(frozen=True)
class Encuadre:
    """Lleva coordenadas proyectadas a píxeles dentro de una caja."""

    proyectar: Proyeccion
    x0: float
    y0: float
    escala: float
    desplazamiento: Punto

    def __call__(self, lon: float, lat: float) -> Punto:
        x, y = self.proyectar(lon, lat)
        return (
            self.desplazamiento[0] + (x - self.x0) * self.escala,
            self.desplazamiento[1] + (y - self.y0) * self.escala,
        )


def encuadrar(
    proyectar: Proyeccion, caja: tuple[float, float, float, float], ancho: float, alto: float,
    origen: Punto = (0.0, 0.0),
) -> Encuadre:
    lon0, lat0, lon1, lat1 = caja
    muestras = [proyectar(lon, lat) for lon in (lon0, (lon0 + lon1) / 2, lon1) for lat in (lat0, lat1)]
    xs, ys = [m[0] for m in muestras], [m[1] for m in muestras]
    escala = min(ancho / (max(xs) - min(xs)), alto / (max(ys) - min(ys)))
    sobra_x = ancho - (max(xs) - min(xs)) * escala
    sobra_y = alto - (max(ys) - min(ys)) * escala
    return Encuadre(
        proyectar, min(xs), min(ys), escala, (origen[0] + sobra_x / 2, origen[1] + sobra_y / 2)
    )


def caja_mundo(lugares: Sequence[Punto]) -> tuple[float, float, float, float] | None:
    """Caja que abarca los lugares con margen, o None si conviene el mundo entero."""
    lons = [lon for lon, _ in lugares]
    lats = [lat for _, lat in lugares]
    ancho = max(max(lons) - min(lons), 30.0) * 1.5
    alto = max(max(lats) - min(lats), 18.0) * 1.5
    if ancho > 200:
        return None
    centro_lon, centro_lat = (max(lons) + min(lons)) / 2, (max(lats) + min(lats)) / 2
    return (
        max(centro_lon - ancho / 2, -180), max(centro_lat - alto / 2, -85),
        min(centro_lon + ancho / 2, 180), min(centro_lat + alto / 2, 85),
    )


# ---------------------------------------------------------------------------
# Mapa listo para dibujar
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Capa:
    relleno: str
    trazos: list[Anillo]  # en píxeles
    rectangulo: tuple[float, float, float, float] | None = None  # recuadro: x, y, ancho, alto


@dataclass(frozen=True)
class MapaDibujado:
    ancho: float
    alto: float
    capas: list[Capa]
    situar: Callable[[float, float], Punto]


def _simplificar(anillo: Anillo, tolerancia: float = 0.8) -> Anillo:
    if len(anillo) < 4:
        return anillo
    resultado = [anillo[0]]
    for punto in anillo[1:-1]:
        ultimo = resultado[-1]
        if abs(punto[0] - ultimo[0]) + abs(punto[1] - ultimo[1]) >= tolerancia:
            resultado.append(punto)
    resultado.append(anillo[-1])
    return resultado


def _proyectar_formas(
    lista: Sequence[Forma], encuadre: Callable[[float, float], Punto], ancho: float, alto: float,
    filtro: Callable[[float, float], bool] = lambda lon, lat: True,
) -> Iterator[Anillo]:
    for forma in lista:
        for poligono in forma.poligonos:
            exterior = poligono[0]
            if not exterior or not any(filtro(lon, lat) for lon, lat in exterior[:: max(1, len(exterior) // 20)]):
                continue
            for anillo in poligono[:1]:  # sin huecos: a esta escala no se ven
                pixeles = [encuadre(lon, lat) for lon, lat in anillo]
                xs, ys = [p[0] for p in pixeles], [p[1] for p in pixeles]
                if max(xs) < 0 or min(xs) > ancho or max(ys) < 0 or min(ys) > alto:
                    continue
                yield _simplificar(pixeles)


def _hay_salto_de_antimeridiano(anillo: Anillo, ancho: float) -> bool:
    return any(abs(a[0] - b[0]) > ancho / 2 for a, b in pairwise(anillo))


def dibujar_mapa(
    region: str, lugares: Sequence[Punto], ancho: float, alto: float, carpeta_node: Path = CARPETA_NODE
) -> MapaDibujado:
    """Proyecta la región y devuelve las capas en píxeles y una función para situar lugares."""
    mundo_50 = carpeta_node / "world-atlas" / "countries-50m.json"
    mundo_110 = carpeta_node / "world-atlas" / "countries-110m.json"
    if region == "espana":
        regiones = formas(carpeta_node / "es-atlas" / "es" / "autonomous_regions.json", "autonomous_regions")
        lado = alto * 0.26
        recuadro = (0.0, alto - lado, lado * 2.4, lado)
        principal = encuadrar(equirrectangular(40), CAJAS["espana"], ancho, alto)
        canarias = encuadrar(
            equirrectangular(28.5), CAJA_CANARIAS, recuadro[2] - 16, recuadro[3] - 16,
            (recuadro[0] + 8, recuadro[1] + 8),
        )

        def situar(lon: float, lat: float) -> Punto:
            return canarias(lon, lat) if lon < -13 and lat < 30 else principal(lon, lat)

        vecinos = [f for f in formas(mundo_50, "countries") if f.nombre != "Spain"]
        capas = [
            Capa(TIERRA_VECINA, list(_proyectar_formas(vecinos, principal, ancho, alto))),
            Capa(TIERRA, list(_proyectar_formas(
                regiones, principal, ancho, alto, lambda lon, lat: not (lon < -13 and lat < 30)
            ))),
            Capa(MAR, [], recuadro),
            Capa(TIERRA, list(_proyectar_formas(
                regiones, canarias, ancho, alto, lambda lon, lat: lon < -13 and lat < 30
            ))),
        ]
        return MapaDibujado(ancho, alto, capas, situar)

    caja = caja_mundo(lugares) if lugares else None
    if region == "europa" and caja is None:
        caja = CAJAS["europa"]
    if caja is None:
        encuadre = encuadrar(equal_earth, (-180, -60, 180, 85), ancho, alto)
        paises = formas(mundo_110, "countries")
    else:
        encuadre = encuadrar(equirrectangular((caja[1] + caja[3]) / 2), caja, ancho, alto)
        paises = formas(mundo_50, "countries")
    trazos = [
        t for t in _proyectar_formas(paises, encuadre, ancho, alto)
        if not _hay_salto_de_antimeridiano(t, ancho)
    ]
    return MapaDibujado(ancho, alto, [Capa(TIERRA, trazos)], encuadre)


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------


def ruta_svg(anillos: Sequence[Anillo]) -> str:
    partes = []
    for anillo in anillos:
        if len(anillo) < 3:
            continue
        inicio, *resto = anillo
        cuerpo = " ".join(f"{x:.1f} {y:.1f}" for x, y in resto)
        partes.append(f"M{inicio[0]:.1f} {inicio[1]:.1f}L{cuerpo}Z")
    return "".join(partes)


def png_de_mapa(mapa: MapaDibujado, ruta: Path, escala: int = 2) -> None:
    """Fondo del mapa para el PPTX. Los lugares se ponen encima como formas editables."""
    lienzo = Image.new("RGB", (round(mapa.ancho * escala), round(mapa.alto * escala)), MAR)
    dibujo = ImageDraw.Draw(lienzo)
    for capa in mapa.capas:
        if capa.rectangulo is not None:
            x, y, ancho, alto = capa.rectangulo
            dibujo.rectangle(
                [x * escala, y * escala, (x + ancho) * escala, (y + alto) * escala],
                fill=capa.relleno, outline=RECUADRO, width=2,
            )
        for anillo in capa.trazos:
            if len(anillo) >= 3:
                puntos = [(x * escala, y * escala) for x, y in anillo]
                dibujo.polygon(puntos, fill=capa.relleno, outline=BORDE)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    lienzo.save(ruta, "PNG", optimize=True)
