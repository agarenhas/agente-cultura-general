"""Formatos de los archivos JSON (sección 4 de la especificación).

Todos los modelos rechazan campos desconocidos. Las reglas que dependen de
`config/` o de otros archivos están en `validacion.py`; aquí solo va la forma.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

PATRON_TEMA_ID = r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(-[a-z0-9]+)*$"
PATRON_AFIRMACION = r"^A\d{2,3}$"
PATRON_TEST_ID = r"^\d{4}-S\d{2}$"


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


def contar_palabras(texto: str) -> int:
    return len(re.findall(r"[\w’'-]+", texto))


# ---------------------------------------------------------------------------
# tema.json
# ---------------------------------------------------------------------------


class Tema(Estricto):
    id: str = Field(pattern=PATRON_TEMA_ID)
    numero: int = Field(ge=1)
    fecha: date
    catalogo_id: str
    titulo: str = Field(min_length=1)
    pregunta: str = Field(min_length=1)
    qid: str = Field(pattern=r"^Q\d+$")
    ambito: str
    categoria: str
    prob_ambito: float = Field(ge=0, le=1)
    prob_categoria: float = Field(ge=0, le=1)
    semilla: int
    version_pesos: str

    @model_validator(mode="after")
    def _id_empieza_por_fecha(self) -> Tema:
        if not self.id.startswith(self.fecha.isoformat()):
            raise ValueError("el id debe empezar por la fecha")
        return self


# ---------------------------------------------------------------------------
# dosier.json
# ---------------------------------------------------------------------------


class Fuente(Estricto):
    url: str = Field(pattern=r"^https://")
    titulo: str = Field(min_length=1)
    editor: str = Field(min_length=1)
    nivel: int = Field(ge=1, le=4)
    consultada: date
    apoyo: str = Field(min_length=1)

    @model_validator(mode="after")
    def _apoyo_breve(self) -> Fuente:
        if contar_palabras(self.apoyo) > 25:
            raise ValueError("el apoyo pasa de 25 palabras: resume, no copies")
        return self


class Cifra(Estricto):
    valor: float | None = None
    unidad: str | None = None
    anio: int | None = None


TipoAfirmacion = Literal["hecho", "fecha", "cifra", "definicion", "interpretacion"]


class Afirmacion(Estricto):
    id: str = Field(pattern=PATRON_AFIRMACION)
    texto: str = Field(min_length=1)
    tipo: TipoAfirmacion
    nucleo: bool
    caduca: bool
    cifra: Cifra | None = None
    fuentes: list[Fuente]

    @model_validator(mode="after")
    def _cifra_solo_en_su_tipo(self) -> Afirmacion:
        if self.cifra is not None and self.tipo != "cifra":
            raise ValueError("`cifra` solo aparece en las afirmaciones de tipo cifra")
        return self


class Postura(Estricto):
    quien: str = Field(min_length=1)
    que_sostiene: str = Field(min_length=1)
    argumentos: list[str]
    afirmaciones: list[str]


class Dosier(Estricto):
    tema_id: str
    pregunta_guia: str = Field(min_length=1)
    polemico: bool
    afirmaciones: list[Afirmacion] = Field(min_length=1)
    posturas: list[Postura] = []
    dudas: list[str] = []
    dominios_que_faltan: list[str] = []

    @model_validator(mode="after")
    def _ids_unicos(self) -> Dosier:
        ids = [afirmacion.id for afirmacion in self.afirmaciones]
        if len(ids) != len(set(ids)):
            raise ValueError("hay ids de afirmación repetidos")
        return self


# ---------------------------------------------------------------------------
# verificacion.json
# ---------------------------------------------------------------------------

Veredicto = Literal["confirmada", "corregida", "descartada"]
VEREDICTOS_VALIDOS: frozenset[str] = frozenset({"confirmada", "corregida"})


class AfirmacionVerificada(Estricto):
    id: str = Field(pattern=PATRON_AFIRMACION)
    veredicto: Veredicto
    texto_final: str
    paginas_abiertas: list[str]
    fuentes_nuevas: list[Fuente] = []
    motivo: str | None = None


class Neutralidad(Estricto):
    veredicto: Literal["correcta", "corregir"]
    notas: list[str] = []


class Verificacion(Estricto):
    tema_id: str
    rehacer: bool
    motivo_rehacer: str | None = None
    polemico: bool
    afirmaciones: list[AfirmacionVerificada]
    neutralidad: Neutralidad

    def validas(self) -> dict[str, AfirmacionVerificada]:
        """Afirmaciones confirmadas o corregidas, por id."""
        return {a.id: a for a in self.afirmaciones if a.veredicto in VEREDICTOS_VALIDOS}


# ---------------------------------------------------------------------------
# grafo.json
# ---------------------------------------------------------------------------


TipoEntidad = Literal["persona", "lugar", "obra", "hecho", "organizacion", "concepto"]
TIPOS_ENTIDAD: tuple[str, ...] = get_args(TipoEntidad)
ID_ONTOLOGIA = r"^[a-z][a-z0-9_]*$"


class Entidad(Estricto):
    clave: str = Field(pattern=r"^E\d{2,3}$")
    qid: str | None = Field(default=None, pattern=r"^Q\d+$")
    nombre: str = Field(min_length=1)
    tipo: TipoEntidad
    # Subclase de la ontología, más precisa que el tipo (ciudad, tratado…). Sin ella, el tipo.
    clase: str | None = Field(default=None, pattern=ID_ONTOLOGIA)

    @property
    def clase_efectiva(self) -> str:
        return self.clase or self.tipo


def clave_global(tema_id: str, entidad: Entidad) -> str:
    """El qid une la misma entidad entre temas; sin qid, la entidad es solo de su tema."""
    return entidad.qid or f"{tema_id}/{entidad.clave}"


class Relacion(Estricto):
    origen: str
    tipo: str = Field(pattern=ID_ONTOLOGIA)
    destino: str
    afirmacion: str


class Conexion(Estricto):
    tema_id: str
    por: str
    frase: str = Field(min_length=1)


class Grafo(Estricto):
    tema_id: str
    entidades: list[Entidad]
    relaciones: list[Relacion]
    conexiones: list[Conexion] = Field(default=[], max_length=3)


# ---------------------------------------------------------------------------
# ontologia.json: clases y relaciones que pueden usar los grafos
# ---------------------------------------------------------------------------


class ClaseOntologia(Estricto):
    id: str = Field(pattern=ID_ONTOLOGIA)
    etiqueta: str = Field(min_length=1)
    padre: str | None = None  # solo las seis clases raíz, que son los tipos de entidad, no tienen
    wikidata: str = Field(pattern=r"^Q\d+$")
    descripcion: str = Field(min_length=1)
    alta: str = Field(min_length=1)  # "base" o el tema que la añadió


class RelacionOntologia(Estricto):
    id: str = Field(pattern=ID_ONTOLOGIA)
    etiqueta: str = Field(min_length=1)
    dominio: list[str] = Field(min_length=1)
    rango: list[str] = Field(min_length=1)
    # Propiedad de Wikidata con el mismo sentido. Solo la relación genérica va sin ella.
    wikidata: str | None = Field(pattern=r"^P\d+$")
    descripcion: str = Field(min_length=1)
    alta: str = Field(min_length=1)


class Ontologia(Estricto):
    clases: list[ClaseOntologia]
    relaciones: list[RelacionOntologia]

    def clase(self, clase_id: str) -> ClaseOntologia | None:
        return next((c for c in self.clases if c.id == clase_id), None)

    def relacion(self, relacion_id: str) -> RelacionOntologia | None:
        return next((r for r in self.relaciones if r.id == relacion_id), None)

    def ascendientes(self, clase_id: str) -> list[str]:
        """La clase y sus padres hasta la raíz; se corta si hay un ciclo."""
        cadena: list[str] = []
        actual: str | None = clase_id
        while actual is not None and actual not in cadena:
            cadena.append(actual)
            encontrada = self.clase(actual)
            actual = encontrada.padre if encontrada else None
        return cadena


# ---------------------------------------------------------------------------
# presentacion.json
# ---------------------------------------------------------------------------


class ConFuentes(Estricto):
    """Elemento visible: lleva las afirmaciones que lo respaldan."""

    afirmaciones: list[str]


class Texto(ConFuentes):
    texto: str = Field(min_length=1)


class Lugar(ConFuentes):
    nombre: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    texto: str = ""
    destacado: bool = False


class Hito(ConFuentes):
    cuando: str = Field(min_length=1)
    que: str = Field(min_length=1)
    destacado: bool = False


class DatoCifra(ConFuentes):
    valor: str = Field(min_length=1, max_length=12)
    unidad: str = ""
    contexto: str = Field(min_length=1)
    destacado: bool = False


class Punto(ConFuentes):
    etiqueta: str = Field(min_length=1)
    valor: float
    destacado: bool = False


class Paso(ConFuentes):
    texto: str = Field(min_length=1)
    destacado: bool = False


class Ficha(ConFuentes):
    nombre: str = Field(min_length=1)
    texto: str = Field(min_length=1)
    imagen: str | None = None


class FilaComparativa(ConFuentes):
    criterio: str = Field(min_length=1)
    valores: list[str] = Field(min_length=2, max_length=2)


class Llamada(ConFuentes):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    texto: str = Field(min_length=1)


class PosturaVisible(ConFuentes):
    quien: str = Field(min_length=1)
    texto: str = Field(min_length=1)


class DiapositivaBase(Estricto):
    titulo: str = Field(min_length=1)
    notas: str = ""
    afirmaciones: list[str]

    def textos_visibles(self) -> list[str]:
        return [self.titulo]

    def elementos(self) -> list[ConFuentes]:
        return []

    def claves_imagen(self) -> list[str]:
        return []


def _un_destacado(
    elementos: list[Lugar] | list[Hito] | list[DatoCifra] | list[Punto] | list[Paso],
) -> None:
    if sum(elemento.destacado for elemento in elementos) > 1:
        raise ValueError("el color de la sala marca un solo elemento por diapositiva")


class Portada(DiapositivaBase):
    tipo: Literal["portada"]
    gancho: str = Field(min_length=1)
    imagen: str

    def textos_visibles(self) -> list[str]:
        return [self.titulo, self.gancho]

    def claves_imagen(self) -> list[str]:
        return [self.imagen]


class IdeaClave(DiapositivaBase):
    tipo: Literal["idea_clave"]
    frases: list[Texto] = Field(min_length=3, max_length=3)

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(f.texto for f in self.frases)]

    def elementos(self) -> list[ConFuentes]:
        return list(self.frases)


class Contexto(DiapositivaBase):
    """Para situarse: qué es, dónde y cuándo, y por qué importa."""

    tipo: Literal["contexto"]
    que_es: Texto
    donde_y_cuando: Texto
    por_que_importa: Texto

    def partes(self) -> list[tuple[str, Texto]]:
        return [
            ("Qué es", self.que_es),
            ("Dónde y cuándo", self.donde_y_cuando),
            ("Por qué importa", self.por_que_importa),
        ]

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(texto.texto for _, texto in self.partes())]

    def elementos(self) -> list[ConFuentes]:
        return [texto for _, texto in self.partes()]


class Mapa(DiapositivaBase):
    tipo: Literal["mapa"]
    region: Literal["mundo", "europa", "espana"]
    recorrido: bool = False
    lugares: list[Lugar] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def _destacado(self) -> Mapa:
        _un_destacado(self.lugares)
        return self

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(t for lugar in self.lugares for t in (lugar.nombre, lugar.texto))]

    def elementos(self) -> list[ConFuentes]:
        return list(self.lugares)


class Cronologia(DiapositivaBase):
    tipo: Literal["cronologia"]
    hitos: list[Hito] = Field(min_length=4, max_length=7)

    @model_validator(mode="after")
    def _destacado(self) -> Cronologia:
        _un_destacado(self.hitos)
        return self

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(t for h in self.hitos for t in (h.cuando, h.que))]

    def elementos(self) -> list[ConFuentes]:
        return list(self.hitos)


class Cifras(DiapositivaBase):
    tipo: Literal["cifras"]
    cifras: list[DatoCifra] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def _destacado(self) -> Cifras:
        _un_destacado(self.cifras)
        return self

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(t for c in self.cifras for t in (c.valor, c.unidad, c.contexto))]

    def elementos(self) -> list[ConFuentes]:
        return list(self.cifras)


class Grafico(DiapositivaBase):
    tipo: Literal["grafico"]
    forma: Literal["barras", "lineas"]
    unidad: str = Field(min_length=1)
    fuente: str = Field(min_length=1)
    puntos: list[Punto] = Field(min_length=2, max_length=12)

    @model_validator(mode="after")
    def _destacado(self) -> Grafico:
        _un_destacado(self.puntos)
        return self

    def textos_visibles(self) -> list[str]:
        return [self.titulo, self.unidad, self.fuente, *(p.etiqueta for p in self.puntos)]

    def elementos(self) -> list[ConFuentes]:
        return list(self.puntos)


class Proceso(DiapositivaBase):
    tipo: Literal["proceso"]
    pasos: list[Paso] = Field(min_length=3, max_length=6)

    @model_validator(mode="after")
    def _destacado(self) -> Proceso:
        _un_destacado(self.pasos)
        return self

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(p.texto for p in self.pasos)]

    def elementos(self) -> list[ConFuentes]:
        return list(self.pasos)


class Fichas(DiapositivaBase):
    tipo: Literal["fichas"]
    fichas: list[Ficha] = Field(min_length=2, max_length=4)

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(t for f in self.fichas for t in (f.nombre, f.texto))]

    def elementos(self) -> list[ConFuentes]:
        return list(self.fichas)

    def claves_imagen(self) -> list[str]:
        return [f.imagen for f in self.fichas if f.imagen]


class Comparativa(DiapositivaBase):
    tipo: Literal["comparativa"]
    columnas: list[str] = Field(min_length=2, max_length=2)
    filas: list[FilaComparativa] = Field(min_length=2, max_length=5)

    def textos_visibles(self) -> list[str]:
        return [
            self.titulo,
            *self.columnas,
            *(t for f in self.filas for t in (f.criterio, *f.valores)),
        ]

    def elementos(self) -> list[ConFuentes]:
        return list(self.filas)


class ImagenComentada(DiapositivaBase):
    tipo: Literal["imagen_comentada"]
    imagen: str
    llamadas: list[Llamada] = Field(min_length=1, max_length=4)

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(ll.texto for ll in self.llamadas)]

    def elementos(self) -> list[ConFuentes]:
        return list(self.llamadas)

    def claves_imagen(self) -> list[str]:
        return [self.imagen]


class Foto(DiapositivaBase):
    """Una imagen a toda la diapositiva, con el titular y un texto breve en una franja de color."""

    tipo: Literal["foto"]
    imagen: str
    texto: Texto

    def textos_visibles(self) -> list[str]:
        return [self.titulo, self.texto.texto]

    def elementos(self) -> list[ConFuentes]:
        return [self.texto]

    def claves_imagen(self) -> list[str]:
        return [self.imagen]


class Mito(DiapositivaBase):
    tipo: Literal["mito"]
    se_cree: Texto
    se_sabe: Texto

    def textos_visibles(self) -> list[str]:
        return [self.titulo, self.se_cree.texto, self.se_sabe.texto]

    def elementos(self) -> list[ConFuentes]:
        return [self.se_cree, self.se_sabe]


class Posturas(DiapositivaBase):
    tipo: Literal["posturas"]
    posturas: list[PosturaVisible] = Field(min_length=2, max_length=4)

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(t for p in self.posturas for t in (p.quien, p.texto))]

    def elementos(self) -> list[ConFuentes]:
        return list(self.posturas)


class Conexiones(DiapositivaBase):
    """Sus vínculos salen de `grafo.json`; los dibuja el código."""

    tipo: Literal["conexiones"]


class Resumen(DiapositivaBase):
    tipo: Literal["resumen"]
    puntos: list[Texto] = Field(min_length=5, max_length=5)

    def textos_visibles(self) -> list[str]:
        return [self.titulo, *(p.texto for p in self.puntos)]

    def elementos(self) -> list[ConFuentes]:
        return list(self.puntos)


Diapositiva = Annotated[
    Portada
    | Contexto
    | IdeaClave
    | Mapa
    | Cronologia
    | Cifras
    | Grafico
    | Proceso
    | Fichas
    | Comparativa
    | ImagenComentada
    | Foto
    | Mito
    | Posturas
    | Conexiones
    | Resumen,
    Field(discriminator="tipo"),
]

TIPOS_VISUALES: frozenset[str] = frozenset(
    {
        "portada",
        "mapa",
        "cronologia",
        "cifras",
        "grafico",
        "proceso",
        "fichas",
        "comparativa",
        "imagen_comentada",
        "foto",
        "conexiones",
    }
)


class Imagen(Estricto):
    clave: str = Field(pattern=r"^I\d+$")
    archivo: str = Field(pattern=r"^medios/[a-z0-9_-]+\.jpe?g$")
    alt: str
    autor: str
    licencia: str
    enlace: str


class Presentacion(Estricto):
    tema_id: str
    diapositivas: list[Diapositiva] = Field(min_length=1)
    imagenes: list[Imagen] = []

    def imagen(self, clave: str) -> Imagen | None:
        return next((i for i in self.imagenes if i.clave == clave), None)


# ---------------------------------------------------------------------------
# preguntas.json
# ---------------------------------------------------------------------------


class Pregunta(Estricto):
    id: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}-P\d+$")
    enunciado: str = Field(min_length=1)
    opciones: list[str]
    correcta: int = Field(ge=0)
    explicacion: str = Field(min_length=1)
    dificultad: Literal["facil", "media", "dificil"]
    afirmaciones: list[str] = Field(min_length=1)
    diapositiva: int = Field(ge=1)
    caduca: bool
    retirada: bool


class Preguntas(Estricto):
    tema_id: str
    preguntas: list[Pregunta]


# ---------------------------------------------------------------------------
# Archivos .jsonl
# ---------------------------------------------------------------------------


class TestPublicado(Estricto):
    __test__ = False  # que pytest no lo tome por una clase de pruebas

    id: str = Field(pattern=PATRON_TEST_ID)
    fecha: date
    semilla: int
    preguntas: list[str] = Field(min_length=1)


class Correccion(Estricto):
    fecha: date
    tema: str
    id: str
    texto_anterior: str
    texto_nuevo: str
    fuente: str
    motivo: str


class Auditoria(Estricto):
    fecha: date
    tema: str
    id: str
    veredicto: Literal["correcta", "incorrecta", "dudosa"]
    comentario: str | None = None


# ---------------------------------------------------------------------------
# Formatos compartidos con el script de Google (sección 15)
# ---------------------------------------------------------------------------


class NovedadTema(Estricto):
    id: str = Field(pattern=r"^tema:[\w-]+$")
    tipo: Literal["tema"]
    fecha: date
    titulo: str
    resumen: list[str] = Field(min_length=3, max_length=3)
    sala: str
    ambito: str
    pieza: int
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    url: str
    pptx: str
    imagen: str | None = None
    imagen_alt: str | None = None
    imagen_credito: str | None = None


class NovedadTest(Estricto):
    id: str = Field(pattern=r"^test:\d{4}-S\d{2}$")
    tipo: Literal["test"]
    fecha: date
    titulo: str
    url: str
    n_preguntas: int = Field(ge=1)
    n_recientes: int = Field(ge=0)


class Novedades(Estricto):
    elementos: list[Annotated[NovedadTema | NovedadTest, Field(discriminator="tipo")]] = Field(
        max_length=14
    )


class PreguntaClave(Estricto):
    id: str
    correcta: int = Field(ge=0)
    tema_id: str
    categoria: str
    ambito: str
    dificultad: Literal["facil", "media", "dificil"]
    edad_dias: int = Field(ge=0)


class Clave(Estricto):
    id: str = Field(pattern=PATRON_TEST_ID)
    fecha: date
    preguntas: list[PreguntaClave] = Field(min_length=1)
