"""Lo que necesitan la web y el PPTX de un tema, calculado una sola vez."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from cultura.config import NOMBRES_AMBITO, NOMBRES_SALA, Config
from cultura.datos import TemaCargado
from cultura.modelos import Correccion, Diapositiva, IdeaClave, Imagen, Tema, Verificacion


@dataclass(frozen=True)
class Referencia:
    editor: str
    titulo: str
    url: str
    consultada: date


REFERENCIAS_POR_DIAPOSITIVA = 16


def partir_referencias(referencias: list[Referencia], tamano: int) -> list[list[Referencia]]:
    """Trozos de `tamano` referencias en orden; una lista vacía da un trozo vacío."""
    if tamano < 1:
        raise ValueError("El tamaño de cada trozo debe ser al menos 1.")
    return [referencias[i : i + tamano] for i in range(0, max(len(referencias), 1), tamano)]


@dataclass(frozen=True)
class ConexionVista:
    tema_id: str
    titulo: str
    pieza: int
    frase: str
    color: str


@dataclass
class VistaTema:
    tema: Tema
    sala: str
    ambito: str
    color: str
    cartela: str
    diapositivas: list[Diapositiva]
    imagenes: dict[str, Imagen]
    referencias: list[Referencia]
    conexiones: list[ConexionVista]
    correcciones: list[Correccion]
    slug: str
    resumen: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.tema.id

    @property
    def nombre_pptx(self) -> str:
        return f"{self.slug}.pptx"

    @property
    def portada(self) -> Imagen | None:
        primera = self.diapositivas[0]
        clave = getattr(primera, "imagen", None)
        return self.imagenes.get(clave) if isinstance(clave, str) else None

    @property
    def grupos_de_referencias(self) -> list[list[Referencia]]:
        """Referencias repartidas en diapositivas; siempre hay al menos una."""
        return partir_referencias(self.referencias, REFERENCIAS_POR_DIAPOSITIVA)

    @property
    def total_diapositivas(self) -> int:
        return len(self.diapositivas) + len(self.grupos_de_referencias)

    def credito(self, imagen: Imagen) -> str:
        return f"{imagen.autor}, {imagen.licencia}, Wikimedia Commons"


def tiene_destacado(diapositiva: Diapositiva) -> bool:
    """Si un elemento lleva el color de la sala; si no, lo lleva la barra bajo el titular."""
    return any(getattr(e, "destacado", False) for e in diapositiva.elementos())


def afirmaciones_usadas(diapositivas: list[Diapositiva]) -> list[str]:
    vistas: dict[str, None] = {}
    for diapositiva in diapositivas:
        for identificador in diapositiva.afirmaciones:
            vistas.setdefault(identificador)
        for elemento in diapositiva.elementos():
            for identificador in elemento.afirmaciones:
                vistas.setdefault(identificador)
    return list(vistas)


def calcular_referencias(cargado: TemaCargado) -> list[Referencia]:
    """Fuentes de las afirmaciones usadas, sin repetir y sin el nivel 4."""
    assert cargado.dosier and cargado.presentacion
    verificacion: Verificacion | None = cargado.verificacion
    nuevas = {a.id: a.fuentes_nuevas for a in verificacion.afirmaciones} if verificacion else {}
    por_id = {a.id: a for a in cargado.dosier.afirmaciones}
    referencias: dict[str, Referencia] = {}
    for identificador in afirmaciones_usadas(cargado.presentacion.diapositivas):
        afirmacion = por_id.get(identificador)
        fuentes = [*(afirmacion.fuentes if afirmacion else []), *nuevas.get(identificador, [])]
        for fuente in fuentes:
            if fuente.nivel <= 3 and fuente.url not in referencias:
                referencias[fuente.url] = Referencia(
                    fuente.editor, fuente.titulo, fuente.url, fuente.consultada
                )
    return sorted(referencias.values(), key=lambda r: (r.editor.casefold(), r.titulo.casefold()))


def crear_vista(
    cargado: TemaCargado,
    config: Config,
    todos: list[TemaCargado],
    correcciones: list[Correccion],
) -> VistaTema:
    tema, presentacion, grafo = cargado.tema, cargado.presentacion, cargado.grafo
    assert tema and presentacion
    salas = config.diseno.colores.salas
    sala = NOMBRES_SALA[tema.categoria]
    ambito = NOMBRES_AMBITO[tema.ambito]
    por_id = {t.id: t.tema for t in todos if t.tema}
    conexiones = []
    for conexion in grafo.conexiones if grafo else []:
        destino = por_id.get(conexion.tema_id)
        if destino is not None:
            conexiones.append(
                ConexionVista(
                    destino.id, destino.titulo, destino.numero, conexion.frase,
                    salas[destino.categoria],
                )
            )
    idea = next((d for d in presentacion.diapositivas if isinstance(d, IdeaClave)), None)
    return VistaTema(
        tema=tema,
        sala=sala,
        ambito=ambito,
        color=salas[tema.categoria],
        cartela=f"Sala de {sala} · {ambito} · Pieza {tema.numero}",
        diapositivas=list(presentacion.diapositivas),
        imagenes={i.clave: i for i in presentacion.imagenes},
        referencias=calcular_referencias(cargado),
        conexiones=conexiones,
        correcciones=[c for c in correcciones if c.tema == tema.id],
        slug=tema.id[11:] or tema.id,
        resumen=[f.texto for f in idea.frases] if idea else [],
    )
