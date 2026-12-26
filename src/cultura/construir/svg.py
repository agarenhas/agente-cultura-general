"""SVG de mapas y gráficos para la versión web. Los textos se escapan aquí."""

from __future__ import annotations

from dataclasses import dataclass

from markupsafe import Markup, escape

from cultura.construir.mapas import RECUADRO, MapaDibujado, dibujar_mapa, ruta_svg
from cultura.modelos import Grafico, Mapa

TINTA = "#14171F"
GRIS = "#9AA1AB"
ANCHO_MAPA, ALTO_MAPA = 900.0, 600.0


@dataclass(frozen=True)
class LugarSituado:
    nombre: str
    texto: str
    x: float
    y: float
    destacado: bool


def situar_lugares(diapositiva: Mapa, mapa: MapaDibujado) -> list[LugarSituado]:
    return [
        LugarSituado(lugar.nombre, lugar.texto, *mapa.situar(lugar.lon, lugar.lat), lugar.destacado)
        for lugar in diapositiva.lugares
    ]


def preparar_mapa(diapositiva: Mapa) -> tuple[MapaDibujado, list[LugarSituado]]:
    mapa = dibujar_mapa(
        diapositiva.region, [(lugar.lon, lugar.lat) for lugar in diapositiva.lugares],
        ANCHO_MAPA, ALTO_MAPA,
    )
    return mapa, situar_lugares(diapositiva, mapa)


def svg_mapa(diapositiva: Mapa, color: str) -> Markup:
    mapa, lugares = preparar_mapa(diapositiva)
    partes = [
        (
            f'<svg class="mapa-svg" viewBox="0 0 {mapa.ancho:.0f} {mapa.alto:.0f}" role="img" '
            f'aria-label="Mapa: {escape(", ".join(lugar.nombre for lugar in lugares))}">'
        )
    ]
    for capa in mapa.capas:
        if capa.rectangulo is not None:
            x, y, ancho, alto = capa.rectangulo
            partes.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{ancho:.1f}" height="{alto:.1f}" '
                f'fill="{capa.relleno}" stroke="{RECUADRO}" stroke-width="1.5"/>'
            )
        if capa.trazos:
            partes.append(
                f'<path d="{ruta_svg(capa.trazos)}" fill="{capa.relleno}" stroke="#FFFFFF" '
                'stroke-width="0.8" stroke-linejoin="round"/>'
            )
    if diapositiva.recorrido and len(lugares) > 1:
        puntos = " ".join(f"{lugar.x:.1f},{lugar.y:.1f}" for lugar in lugares)
        partes.append(
            f'<polyline class="recorrido" points="{puntos}" fill="none" stroke="{TINTA}" '
            'stroke-width="3" stroke-dasharray="1" pathLength="1"/>'
        )
    for orden, lugar in enumerate(lugares):
        relleno = color if lugar.destacado else TINTA
        a_la_izquierda = lugar.x > mapa.ancho * 0.72
        anclaje = "end" if a_la_izquierda else "start"
        desplazamiento = -16 if a_la_izquierda else 16
        partes.append(
            f'<g class="lugar" style="--orden:{orden}">'
            f'<circle cx="{lugar.x:.1f}" cy="{lugar.y:.1f}" r="{11 if lugar.destacado else 8}" '
            f'fill="{relleno}" stroke="#FFFFFF" stroke-width="3"/>'
            f'<text x="{lugar.x + desplazamiento:.1f}" y="{lugar.y + 9:.1f}" text-anchor="{anclaje}" '
            f'class="etiqueta-mapa" fill="{relleno}">{escape(lugar.nombre)}</text></g>'
        )
    partes.append("</svg>")
    return Markup("".join(partes))


def formatear_numero(valor: float) -> str:
    if float(valor).is_integer():
        return f"{int(valor):,}".replace(",", ".")
    return f"{valor:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def svg_grafico(diapositiva: Grafico, color: str) -> Markup:
    ancho, alto = 1400.0, 500.0
    margen_inferior, margen_superior = 70.0, 60.0
    puntos = diapositiva.puntos
    maximo = max(max(p.valor for p in puntos), 0.0) or 1.0
    util = alto - margen_inferior - margen_superior
    paso = ancho / len(puntos)
    partes = [
        (
            f'<svg class="grafico-svg" viewBox="0 0 {ancho:.0f} {alto:.0f}" role="img" '
            f'aria-label="{escape(diapositiva.titulo)}">'
        ),
        (
            f'<line x1="0" x2="{ancho:.0f}" y1="{alto - margen_inferior:.1f}" '
            f'y2="{alto - margen_inferior:.1f}" stroke="{TINTA}" stroke-width="2"/>'
        ),
    ]
    coordenadas = []
    for indice, punto in enumerate(puntos):
        centro = paso * (indice + 0.5)
        altura = max(punto.valor, 0.0) / maximo * util
        cima = alto - margen_inferior - altura
        coordenadas.append((centro, cima))
        relleno = color if punto.destacado else GRIS
        if diapositiva.forma == "barras":
            barra = min(paso * 0.62, 220.0)
            partes.append(
                f'<rect class="barra-grafico" style="--orden:{indice}" x="{centro - barra / 2:.1f}" '
                f'y="{cima:.1f}" width="{barra:.1f}" height="{altura:.1f}" fill="{relleno}"/>'
            )
        partes.append(
            f'<text class="valor-grafico" x="{centro:.1f}" y="{cima - 16:.1f}" text-anchor="middle" '
            f'fill="{color if punto.destacado else TINTA}">{escape(formatear_numero(punto.valor))}</text>'
            f'<text class="etiqueta-grafico" x="{centro:.1f}" y="{alto - margen_inferior + 44:.1f}" '
            f'text-anchor="middle">{escape(punto.etiqueta)}</text>'
        )
    if diapositiva.forma == "lineas":
        trazo = " ".join(f"{x:.1f},{y:.1f}" for x, y in coordenadas)
        partes.insert(
            2,
            f'<polyline class="linea-grafico" points="{trazo}" fill="none" stroke="{GRIS}" '
            'stroke-width="5" pathLength="1" stroke-dasharray="1"/>',
        )
        for (x, y), punto in zip(coordenadas, puntos, strict=True):
            partes.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="10" '
                f'fill="{color if punto.destacado else TINTA}"/>'
            )
    partes.append("</svg>")
    return Markup("".join(partes))
