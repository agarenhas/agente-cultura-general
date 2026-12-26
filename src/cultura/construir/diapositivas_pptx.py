"""PowerPoint editable a partir del mismo JSON que la web.

Las medidas se escriben en píxeles del lienzo de 1600 × 900 de la web y se
convierten aquí: así las dos versiones comparten la composición. Textos y
formas son editables, los gráficos son nativos y las notas van como notas del
orador. Los mapas van como imagen con los lugares encima como formas. python-pptx
no permite crear animaciones.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from itertools import pairwise
from pathlib import Path

from PIL import Image
from pptx import Presentation as CrearPptx
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.presentation import Presentation
from pptx.slide import Slide
from pptx.util import Emu, Pt

from cultura.config import Config
from cultura.construir.mapas import png_de_mapa
from cultura.construir.svg import ANCHO_MAPA, preparar_mapa
from cultura.construir.vista import VistaTema, tiene_destacado
from cultura.modelos import (
    Cifras,
    Comparativa,
    Conexiones,
    Contexto,
    Cronologia,
    Diapositiva,
    Fichas,
    Foto,
    Grafico,
    IdeaClave,
    ImagenComentada,
    Mapa,
    Mito,
    Portada,
    Posturas,
    Proceso,
    Resumen,
)

Trozo = tuple[str, Mapping[str, object]]
Parrafo = str | Sequence[Trozo]

EMU_POR_PX = 12192000 / 1600
PT_POR_PX = 960 / 1600
MARGEN = 96
ANCHO, ALTO = 1600, 900


def px(valor: float) -> Emu:
    return Emu(round(valor * EMU_POR_PX))


def color(hexadecimal: str) -> RGBColor:
    limpio = hexadecimal.lstrip("#")
    return RGBColor(int(limpio[0:2], 16), int(limpio[2:4], 16), int(limpio[4:6], 16))


class Lienzo:
    """Ayudas para dibujar en una diapositiva con las medidas de la web."""

    def __init__(self, diapositiva: Slide, config: Config, sala: str) -> None:
        self.diapositiva = diapositiva
        colores = config.diseno.colores
        self.tinta = colores.tinta
        self.secundario = colores.secundario
        self.linea = "#D5D9DF"
        self.sala = sala
        self.titulares = config.diseno.tipografia["titulares"].pptx
        self.texto = config.diseno.tipografia["texto"].pptx

    def rectangulo(self, x: float, y: float, ancho: float, alto: float, relleno: str) -> None:
        forma = self.diapositiva.shapes.add_shape(MSO_SHAPE.RECTANGLE, px(x), px(y), px(ancho), px(alto))
        forma.fill.solid()
        forma.fill.fore_color.rgb = color(relleno)
        forma.line.fill.background()
        forma.shadow.inherit = False

    def circulo(
        self, x: float, y: float, radio: float, relleno: str, borde: str | None = None,
        texto: str = "", tamano: float = 26,
    ) -> None:
        forma = self.diapositiva.shapes.add_shape(
            MSO_SHAPE.OVAL, px(x - radio), px(y - radio), px(2 * radio), px(2 * radio)
        )
        forma.shadow.inherit = False
        forma.fill.solid()
        forma.fill.fore_color.rgb = color(relleno)
        if borde:
            forma.line.color.rgb = color(borde)
            forma.line.width = px(3)
        else:
            forma.line.fill.background()
        if texto:
            marco = forma.text_frame
            marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
            parrafo = marco.paragraphs[0]
            parrafo.alignment = PP_ALIGN.CENTER
            run = parrafo.add_run()
            run.text = texto
            self._fuente(run, tamano, True, "#FFFFFF", self.titulares)
            marco.vertical_anchor = MSO_ANCHOR.MIDDLE

    def linea_recta(self, x1: float, y1: float, x2: float, y2: float, grosor: float, tono: str) -> None:
        conector = self.diapositiva.shapes.add_connector(
            MSO_CONNECTOR.STRAIGHT, px(x1), px(y1), px(x2), px(y2)
        )
        conector.line.color.rgb = color(tono)
        conector.line.width = px(grosor)

    def _fuente(self, run: object, tamano: float, negrita: bool, tono: str, familia: str) -> None:
        fuente = run.font  # type: ignore[attr-defined]
        fuente.size = Pt(tamano * PT_POR_PX)
        fuente.bold = negrita
        fuente.name = familia
        fuente.color.rgb = color(tono)

    def texto_en(
        self,
        x: float, y: float, ancho: float, alto: float,
        parrafos: Sequence[Parrafo],
        tamano: float = 32,
        negrita: bool = False,
        tono: str | None = None,
        titular: bool = False,
        alineacion: PP_ALIGN = PP_ALIGN.LEFT,
        anclaje: MSO_ANCHOR = MSO_ANCHOR.TOP,
        interlineado: float = 1.15,
        espacio: float = 0,
    ) -> None:
        """Caja de texto. Cada párrafo es un texto o una lista de trozos con su formato."""
        caja = self.diapositiva.shapes.add_textbox(px(x), px(y), px(ancho), px(alto))
        marco = caja.text_frame
        marco.word_wrap = True
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        marco.vertical_anchor = anclaje
        for indice, contenido in enumerate(parrafos):
            parrafo = marco.paragraphs[0] if indice == 0 else marco.add_paragraph()
            parrafo.alignment = alineacion
            parrafo.line_spacing = interlineado
            if espacio and indice:
                parrafo.space_before = Pt(espacio * PT_POR_PX)
            trozos = [(contenido, {})] if isinstance(contenido, str) else contenido
            for texto, formato in trozos:
                run = parrafo.add_run()
                run.text = texto
                self._fuente(
                    run,
                    float(formato.get("tamano", tamano)),  # type: ignore[arg-type]
                    bool(formato.get("negrita", negrita)),
                    str(formato.get("tono", tono or self.tinta)),
                    self.titulares if formato.get("titular", titular) else self.texto,
                )
                if formato.get("tachado"):
                    run.font._element.set("strike", "sngStrike")
                if enlace := formato.get("enlace"):
                    run.hyperlink.address = str(enlace)

    def imagen(
        self, ruta: Path, x: float, y: float, ancho: float, alto: float, modo: str = "cubrir"
    ) -> tuple[float, float, float, float]:
        """Coloca la imagen recortada para cubrir la caja o entera dentro de ella."""
        with Image.open(ruta) as abierta:
            proporcion = abierta.width / abierta.height
        if modo == "contener":
            if proporcion > ancho / alto:
                alto_real = ancho / proporcion
                caja = (x, y + (alto - alto_real) / 2, ancho, alto_real)
            else:
                ancho_real = alto * proporcion
                caja = (x, y, ancho_real, alto)
            self.diapositiva.shapes.add_picture(str(ruta), px(caja[0]), px(caja[1]), px(caja[2]), px(caja[3]))
            return caja
        imagen = self.diapositiva.shapes.add_picture(str(ruta), px(x), px(y), px(ancho), px(alto))
        objetivo = ancho / alto
        if proporcion > objetivo:
            recorte = (1 - objetivo / proporcion) / 2
            imagen.crop_left = imagen.crop_right = recorte
        else:
            recorte = 1 - proporcion / objetivo
            imagen.crop_top, imagen.crop_bottom = recorte * 0.2, recorte * 0.8
        return (x, y, ancho, alto)


# ---------------------------------------------------------------------------
# Diapositivas
# ---------------------------------------------------------------------------


def _cartela(lienzo: Lienzo, vista: VistaTema, numero: int, total: int, sobre_color: bool = False) -> None:
    tono = "#FFFFFF" if sobre_color else lienzo.secundario
    derecha = 896 if sobre_color else MARGEN
    lienzo.linea_recta(MARGEN, 842, ANCHO - derecha, 842, 1, "#FFFFFF" if sobre_color else lienzo.linea)
    lienzo.texto_en(MARGEN, 852, 900, 30, [vista.cartela], 20, tono=tono, titular=True)
    if not sobre_color:
        lienzo.texto_en(ANCHO - MARGEN - 200, 852, 200, 30, [f"{numero} / {total}"], 20,
                        tono=tono, titular=True, alineacion=PP_ALIGN.RIGHT)


def _titular(lienzo: Lienzo, titulo: str, con_barra: bool) -> None:
    lienzo.texto_en(MARGEN, 80, ANCHO - 2 * MARGEN, 150, [titulo], 64, negrita=True, titular=True,
                    interlineado=1.0)
    if con_barra:
        lienzo.rectangulo(MARGEN, 214, 96, 8, lienzo.sala)


def _lista_numerada(lienzo: Lienzo, textos: Sequence[str], y: float, tamano: float, separacion: float) -> None:
    for indice, texto in enumerate(textos):
        arriba = y + indice * separacion
        lienzo.texto_en(MARGEN, arriba, 60, separacion, [str(indice + 1)], tamano, negrita=True,
                        titular=True, tono=lienzo.secundario)
        lienzo.texto_en(MARGEN + 72, arriba, 1150, separacion, [texto], tamano)


def dibujar(lienzo: Lienzo, d: Diapositiva, vista: VistaTema, carpeta_tema: Path, base_url: str) -> None:
    ancho_cuerpo = ANCHO - 2 * MARGEN
    sala = lienzo.sala
    if isinstance(d, Contexto):
        for indice, (etiqueta, parte) in enumerate(d.partes()):
            arriba = 260 + indice * 185
            lienzo.rectangulo(MARGEN, arriba, ancho_cuerpo, 2, lienzo.secundario)
            lienzo.texto_en(MARGEN, arriba + 16, 300, 40, [etiqueta.upper()], 24, negrita=True,
                            titular=True, tono=sala)
            lienzo.texto_en(MARGEN + 340, arriba + 12, ancho_cuerpo - 340, 165, [parte.texto], 30)
    elif isinstance(d, IdeaClave):
        _lista_numerada(lienzo, [f.texto for f in d.frases], 260, 38, 150)
    elif isinstance(d, Resumen):
        _lista_numerada(lienzo, [p.texto for p in d.puntos], 255, 34, 104)
    elif isinstance(d, Mapa):
        mapa, lugares = preparar_mapa(d)
        fondo = carpeta_tema / f".mapa-{id(d)}.png"
        png_de_mapa(mapa, fondo)
        escala = 780 / ANCHO_MAPA
        origen_x, origen_y = MARGEN, 250
        lienzo.diapositiva.shapes.add_picture(str(fondo), px(origen_x), px(origen_y), px(780), px(520))
        fondo.unlink()
        puntos = [(origen_x + lugar.x * escala, origen_y + lugar.y * escala) for lugar in lugares]
        if d.recorrido and len(puntos) > 1:
            for (x1, y1), (x2, y2) in pairwise(puntos):
                lienzo.linea_recta(x1, y1, x2, y2, 3, lienzo.tinta)
        for (x, y), lugar in zip(puntos, lugares, strict=True):
            tono = sala if lugar.destacado else lienzo.tinta
            lienzo.circulo(x, y, 11 if lugar.destacado else 8, tono, "#FFFFFF")
            izquierda = lugar.x > ANCHO_MAPA * 0.72
            lienzo.texto_en(x - 316 if izquierda else x + 14, y - 18, 300, 36, [lugar.nombre], 26,
                            negrita=True, titular=True, tono=tono,
                            alineacion=PP_ALIGN.RIGHT if izquierda else PP_ALIGN.LEFT)
        con_texto = [lugar for lugar in d.lugares if lugar.texto]
        if con_texto:
            parrafos: list[Parrafo] = []
            for lugar_con_texto in con_texto:
                tono = sala if lugar_con_texto.destacado else lienzo.tinta
                parrafos.append([
                    (lugar_con_texto.nombre + "\n", {"negrita": True, "titular": True, "tono": tono}),
                    (lugar_con_texto.texto or "", {"tono": tono}),
                ])
            lienzo.texto_en(MARGEN + 836, 250, ancho_cuerpo - 836, 520, parrafos, 30,
                            anclaje=MSO_ANCHOR.MIDDLE, espacio=22)
    elif isinstance(d, Cronologia):
        y = 370
        lienzo.linea_recta(MARGEN, y, ANCHO - MARGEN, y, 4, lienzo.tinta)
        columna = (ancho_cuerpo + 28) / len(d.hitos)
        for indice, hito in enumerate(d.hitos):
            x = MARGEN + indice * columna
            tono = sala if hito.destacado else lienzo.tinta
            lienzo.circulo(x + 12, y, 12, sala if hito.destacado else "#FFFFFF", tono)
            lienzo.texto_en(x, y + 36, columna - 28, 60, [hito.cuando], 44, negrita=True, titular=True,
                            tono=tono)
            lienzo.texto_en(x, y + 100, columna - 28, 300, [hito.que], 28)
    elif isinstance(d, Cifras):
        n = len(d.cifras)
        columnas = 2 if n in (2, 4) else 3
        filas = 1 if n <= 3 else 2
        ancho_celda = (ancho_cuerpo - (columnas - 1) * 64) / columnas
        alto_celda = 220 if filas == 2 else 300
        y0 = 250 + (520 - filas * alto_celda) / 2
        for indice, cifra in enumerate(d.cifras):
            x = MARGEN + (indice % columnas) * (ancho_celda + 64)
            y = y0 + (indice // columnas) * alto_celda
            tono = sala if cifra.destacado else lienzo.tinta
            tamano = 96 if n == 4 else 128
            trozos: list[Trozo] = [(cifra.valor, {"tamano": tamano})]
            if cifra.unidad:
                trozos.append((" " + cifra.unidad, {"tamano": tamano * 0.4}))
            lienzo.texto_en(x, y, ancho_celda, tamano * 1.1, [trozos], tamano, negrita=True,
                            titular=True, tono=tono, interlineado=1.0)
            lienzo.texto_en(x, y + tamano * 1.15, ancho_celda, 100, [cifra.contexto], 30)
    elif isinstance(d, Grafico):
        datos = CategoryChartData()
        datos.categories = [p.etiqueta for p in d.puntos]
        datos.add_series(d.unidad, [p.valor for p in d.puntos])
        tipo = XL_CHART_TYPE.COLUMN_CLUSTERED if d.forma == "barras" else XL_CHART_TYPE.LINE_MARKERS
        marco = lienzo.diapositiva.shapes.add_chart(
            tipo, px(MARGEN), px(250), px(ancho_cuerpo), px(460), datos
        )
        grafico = marco.chart
        grafico.has_legend = False
        grafico.font.size = Pt(24 * PT_POR_PX)
        grafico.font.name = lienzo.titulares
        eje_valores = grafico.value_axis
        eje_valores.visible = False
        eje_valores.has_major_gridlines = False
        grafico.category_axis.tick_labels.font.size = Pt(26 * PT_POR_PX)
        grafico.category_axis.format.line.color.rgb = color(lienzo.tinta)
        serie = grafico.plots[0].series[0]
        plot = grafico.plots[0]
        plot.has_data_labels = True
        etiquetas = plot.data_labels
        etiquetas.font.size = Pt(34 * PT_POR_PX)
        etiquetas.font.bold = True
        etiquetas.number_format = "#,##0.##"
        etiquetas.number_format_is_linked = False
        etiquetas.position = XL_LABEL_POSITION.OUTSIDE_END if d.forma == "barras" else XL_LABEL_POSITION.ABOVE
        if d.forma == "barras":
            plot.gap_width = 60
            serie.format.fill.solid()
            serie.format.fill.fore_color.rgb = color("#9AA1AB")
        else:
            serie.format.line.color.rgb = color("#9AA1AB")
            serie.format.line.width = px(5)
        for indice, punto in enumerate(d.puntos):
            if punto.destacado:
                elegido = serie.points[indice]
                if d.forma == "barras":
                    elegido.format.fill.solid()
                    elegido.format.fill.fore_color.rgb = color(sala)
                else:
                    elegido.marker.format.fill.solid()
                    elegido.marker.format.fill.fore_color.rgb = color(sala)
        lienzo.texto_en(MARGEN, 724, ancho_cuerpo, 40, [f"{d.unidad} · Fuente: {d.fuente}"], 22,
                        tono=lienzo.secundario, titular=True)
    elif isinstance(d, Proceso):
        n = len(d.pasos)
        columna = (ancho_cuerpo - (n - 1) * 56) / n
        y = 380
        for indice, paso in enumerate(d.pasos):
            x = MARGEN + indice * (columna + 56)
            tono = sala if paso.destacado else lienzo.tinta
            lienzo.rectangulo(x, y, columna, 6, tono)
            lienzo.texto_en(x, y + 24, columna, 70, [str(indice + 1)], 56, negrita=True, titular=True,
                            tono=tono)
            lienzo.texto_en(x, y + 96, columna, 260, [paso.texto], 30)
            if indice < n - 1:
                flecha = lienzo.diapositiva.shapes.add_shape(
                    MSO_SHAPE.ISOSCELES_TRIANGLE, px(x + columna + 12), px(y - 15), px(36), px(36)
                )
                flecha.rotation = 90
                flecha.fill.solid()
                flecha.fill.fore_color.rgb = color(lienzo.tinta)
                flecha.line.fill.background()
                flecha.shadow.inherit = False
    elif isinstance(d, Fichas):
        n = len(d.fichas)
        columna = (ancho_cuerpo - (n - 1) * 48) / n
        alguna_imagen = any(f.imagen in vista.imagenes for f in d.fichas)
        for indice, ficha in enumerate(d.fichas):
            x = MARGEN + indice * (columna + 48)
            y = 250
            imagen = vista.imagenes.get(ficha.imagen) if ficha.imagen else None
            alto_imagen = min(columna * 0.75, 300)
            if imagen is not None:
                lienzo.imagen(carpeta_tema / imagen.archivo, x, y, columna, alto_imagen)
            elif alguna_imagen:
                lienzo.rectangulo(x, y, columna, alto_imagen, "#F4F5F7")
            if alguna_imagen:
                y += alto_imagen + 18
            lienzo.texto_en(x, y, columna, 50, [ficha.nombre], 34, negrita=True, titular=True)
            lienzo.texto_en(x, y + 52, columna, 780 - y - 52, [ficha.texto], 28)
    elif isinstance(d, Comparativa):
        filas = len(d.filas) + 1
        tabla = lienzo.diapositiva.shapes.add_table(
            filas, 3, px(MARGEN), px(250), px(ancho_cuerpo), px(min(520, 90 * filas))
        ).table
        tabla.columns[0].width = px(ancho_cuerpo * 0.26)
        tabla.columns[1].width = tabla.columns[2].width = px(ancho_cuerpo * 0.37)
        contenido = [["", *d.columnas]] + [[f.criterio, *f.valores] for f in d.filas]
        for i, fila in enumerate(contenido):
            for j, valor in enumerate(fila):
                celda = tabla.cell(i, j)
                celda.fill.background()
                marco = celda.text_frame
                marco.word_wrap = True
                marco.paragraphs[0].text = ""
                run = marco.paragraphs[0].add_run()
                run.text = valor
                cabecera, criterio = i == 0, j == 0
                lienzo._fuente(
                    run, 34 if cabecera else (26 if criterio else 30), cabecera or criterio,
                    lienzo.secundario if criterio and not cabecera else lienzo.tinta,
                    lienzo.titulares if cabecera or criterio else lienzo.texto,
                )
        # Sin el estilo por defecto (bandas de color): solo líneas finas, como la web.
        propiedades = tabla._tbl.tblPr
        propiedades.set("bandRow", "0")
        propiedades.set("firstRow", "0")
    elif isinstance(d, ImagenComentada):
        imagen = vista.imagenes.get(d.imagen)
        if imagen is not None:
            x, y, ancho, alto = lienzo.imagen(carpeta_tema / imagen.archivo, MARGEN, 250, 820, 520, "contener")
            for indice, llamada in enumerate(d.llamadas):
                lienzo.circulo(x + llamada.x * ancho, y + llamada.y * alto, 26, lienzo.tinta, "#FFFFFF",
                               str(indice + 1), 26)
            lienzo.texto_en(MARGEN, 776, 820, 26, [vista.credito(imagen)], 15, tono=lienzo.secundario,
                            titular=True)
        llamadas: list[Parrafo] = [[(f"{i + 1}  ", {"negrita": True, "titular": True}), (ll.texto, {})]
                    for i, ll in enumerate(d.llamadas)]
        lienzo.texto_en(MARGEN + 876, 250, ancho_cuerpo - 876, 520, llamadas, 28,
                        anclaje=MSO_ANCHOR.MIDDLE, espacio=20)
    elif isinstance(d, Mito):
        mitad = (ancho_cuerpo - 56) / 2
        lienzo.texto_en(MARGEN, 330, mitad, 40, ["LO QUE SE CREE"], 24, negrita=True, titular=True,
                        tono=lienzo.secundario)
        lienzo.texto_en(MARGEN, 380, mitad, 360, [[(d.se_cree.texto, {"tachado": True})]], 36,
                        tono=lienzo.secundario)
        x = MARGEN + mitad + 56
        lienzo.rectangulo(x, 330, 8, 300, sala)
        lienzo.texto_en(x + 40, 330, mitad - 40, 40, ["LO QUE SE SABE"], 24, negrita=True, titular=True)
        lienzo.texto_en(x + 40, 380, mitad - 40, 360, [d.se_sabe.texto], 36)
    elif isinstance(d, Posturas):
        n = len(d.posturas)
        columna = (ancho_cuerpo - (n - 1) * 56) / n
        for indice, postura in enumerate(d.posturas):
            x = MARGEN + indice * (columna + 56)
            lienzo.rectangulo(x, 330, columna, 6, lienzo.tinta)
            lienzo.texto_en(x, 356, columna, 50, [postura.quien], 34, negrita=True, titular=True)
            lienzo.texto_en(x, 410, columna, 360, [postura.texto], 30)
    elif isinstance(d, Conexiones):
        lienzo.circulo(MARGEN + 110, 510, 110, sala, texto=f"Pieza {vista.tema.numero}", tamano=36)
        n = max(len(vista.conexiones), 1)
        alto = 520 / n
        for indice, conexion in enumerate(vista.conexiones):
            y = 250 + indice * alto + (alto - 150) / 2
            lienzo.linea_recta(MARGEN + 230, y + 24, MARGEN + 350, y + 24, 3, lienzo.tinta)
            enlace = f"{base_url}temas/{conexion.tema_id}/"
            lienzo.texto_en(MARGEN + 370, y - 26, 1000, 30, [f"PIEZA {conexion.pieza}"], 20, negrita=True,
                            titular=True, tono=lienzo.secundario)
            lienzo.texto_en(MARGEN + 370, y + 4, 1000, 50,
                            [[(conexion.titulo, {"enlace": enlace})]], 34, negrita=True, titular=True)
            lienzo.texto_en(MARGEN + 370, y + 56, 1000, 90, [conexion.frase], 28)


def crear_pptx(vista: VistaTema, config: Config, carpeta_tema: Path, destino: Path, base_url: str) -> None:
    presentacion: Presentation = CrearPptx()
    presentacion.slide_width = px(ANCHO)
    presentacion.slide_height = px(ALTO)
    presentacion.core_properties.title = vista.tema.titulo
    presentacion.core_properties.subject = vista.cartela
    presentacion.core_properties.language = "es-ES"
    blanca = presentacion.slide_layouts[6]
    referencias = vista.grupos_de_referencias
    total = vista.total_diapositivas

    for numero, d in enumerate(vista.diapositivas, start=1):
        diapositiva = presentacion.slides.add_slide(blanca)
        lienzo = Lienzo(diapositiva, config, vista.color)
        if isinstance(d, Portada):
            lienzo.rectangulo(0, 0, ANCHO, ALTO, vista.color)
            imagen = vista.imagenes.get(d.imagen)
            if imagen is not None:
                lienzo.imagen(carpeta_tema / imagen.archivo, 800, 0, 800, ALTO)
                lienzo.texto_en(812, 862, 776, 26, [vista.credito(imagen)], 15, tono="#FFFFFF",
                                titular=True, alineacion=PP_ALIGN.RIGHT)
            lienzo.texto_en(MARGEN, 120, 680, 280, [str(vista.tema.numero)], 300, negrita=True,
                            titular=True, tono="#FFFFFF", interlineado=0.85, anclaje=MSO_ANCHOR.BOTTOM)
            lienzo.texto_en(MARGEN, 420, 640, 230, [d.titulo], 72, negrita=True, titular=True,
                            tono="#FFFFFF", interlineado=1.0, anclaje=MSO_ANCHOR.BOTTOM)
            lienzo.texto_en(MARGEN, 668, 640, 110, [d.gancho], 34, tono="#FFFFFF")
            _cartela(lienzo, vista, numero, total, sobre_color=True)
        elif isinstance(d, Foto):
            lienzo.rectangulo(0, 0, ANCHO, ALTO, lienzo.tinta)
            imagen = vista.imagenes.get(d.imagen)
            if imagen is not None:
                lienzo.imagen(carpeta_tema / imagen.archivo, 0, 0, ANCHO, ALTO - 300)
                lienzo.texto_en(ANCHO - 800, ALTO - 340, 784, 26, [vista.credito(imagen)], 15,
                                tono="#FFFFFF", titular=True, alineacion=PP_ALIGN.RIGHT)
            lienzo.rectangulo(0, ALTO - 300, ANCHO, 300, vista.color)
            lienzo.texto_en(MARGEN, ALTO - 270, ANCHO - 2 * MARGEN, 70, [d.titulo], 50, negrita=True,
                            titular=True, tono="#FFFFFF", interlineado=1.0)
            lienzo.texto_en(MARGEN, ALTO - 196, ANCHO - 2 * MARGEN, 130, [d.texto.texto], 28,
                            tono="#FFFFFF")
            _cartela(lienzo, vista, numero, total, sobre_color=True)
        else:
            _titular(lienzo, d.titulo, not tiene_destacado(d))
            dibujar(lienzo, d, vista, carpeta_tema, base_url)
            _cartela(lienzo, vista, numero, total)
        if d.notas:
            diapositiva.notes_slide.notes_text_frame.text = d.notas

    for parte, grupo in enumerate(referencias, start=1):
        diapositiva = presentacion.slides.add_slide(blanca)
        lienzo = Lienzo(diapositiva, config, vista.color)
        titulo = "Referencias" if len(referencias) == 1 else f"Referencias ({parte} de {len(referencias)})"
        _titular(lienzo, titulo, False)
        mitad = (len(grupo) + 1) // 2
        for columna, trozo in enumerate((grupo[:mitad], grupo[mitad:])):
            citas: list[Parrafo] = [[(f"{r.editor}. {r.titulo}. ", {"enlace": r.url}),
                         (f"Consultada el {r.consultada:%d/%m/%Y}.", {"tono": lienzo.secundario})]
                        for r in trozo]
            if citas:
                lienzo.texto_en(MARGEN + columna * 728, 230, 680, 440, citas, 18, espacio=6)
        if parte == len(referencias) and vista.imagenes:
            creditos: list[Parrafo] = [[(f"{i.alt}: {i.autor}, {i.licencia}. ", {}), ("Origen", {"enlace": i.enlace})]
                        for i in vista.imagenes.values()]
            titulo_creditos: list[Trozo] = [("Imágenes", {"negrita": True, "titular": True})]
            lienzo.texto_en(MARGEN, 690, ANCHO - 2 * MARGEN, 140, [titulo_creditos, *creditos], 16)
        _cartela(lienzo, vista, len(vista.diapositivas) + parte, total)

    destino.parent.mkdir(parents=True, exist_ok=True)
    salida = io.BytesIO()
    presentacion.save(salida)
    destino.write_bytes(salida.getvalue())


def textos_de_pptx(ruta: Path) -> list[list[str]]:
    """Textos de cada diapositiva, para las pruebas."""
    resultado = []
    for diapositiva in CrearPptx(str(ruta)).slides:
        textos = []
        for forma in diapositiva.shapes:
            if forma.has_text_frame:
                textos.append(forma.text_frame.text)
            if forma.has_table:
                textos += [c.text for fila in forma.table.rows for c in fila.cells]
        resultado.append(textos)
    return resultado

