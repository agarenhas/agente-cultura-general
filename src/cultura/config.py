"""Lectura de los archivos de `config/` en modelos con tipos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

RAIZ = Path(__file__).resolve().parents[2]


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConfigTemas(Estricto):
    ambitos: dict[str, float]
    categorias: dict[str, float]
    alfa: float
    descanso_categoria_dias: int
    meses_de_carencia: int
    minimo_pendientes_por_ambito: int


class ConfigVerificacion(Estricto):
    fuentes_minimas: int
    max_descartadas: float


class ConfigPresentacion(Estricto):
    min_diapositivas: int
    max_diapositivas: int
    max_palabras: int
    min_palabras_notas: int
    max_palabras_notas: int
    min_proporcion_visual: float
    min_tipos_distintos: int
    max_repeticiones: int
    max_cronologias: int
    min_diapositivas_con_imagen: int


class ConfigPreguntas(Estricto):
    por_tema: int
    opciones: int


class ConfigTest(Estricto):
    n_preguntas: int
    tau_dias: float
    beta: float
    penalizacion_repeticion: float
    tope_por_tema: int
    descanso_tests: int
    cupos_dificultad: dict[Literal["facil", "media", "dificil"], int] | None = None

    @model_validator(mode="after")
    def cupos_suman(self) -> ConfigTest:
        if self.cupos_dificultad is not None and sum(self.cupos_dificultad.values()) != self.n_preguntas:
            raise ValueError("test.cupos_dificultad debe sumar test.n_preguntas")
        return self


class ConfigResultados(Estricto):
    url_envio: str


class Sistema(Estricto):
    zona_horaria: str
    temas: ConfigTemas
    verificacion: ConfigVerificacion
    presentacion: ConfigPresentacion
    preguntas: ConfigPreguntas
    test: ConfigTest
    resultados: ConfigResultados


class Nivel(Estricto):
    nombre: str
    dominios: list[str]


class Fuentes(Estricto):
    reglas: list[str]
    niveles: dict[int, Nivel]

    def nivel_de_dominio(self) -> dict[str, int]:
        return {
            dominio: numero for numero, nivel in self.niveles.items() for dominio in nivel.dominios
        }


class Tipografia(Estricto):
    web: str
    pptx: str
    peso: int


class Colores(Estricto):
    tinta: str
    secundario: str
    fondo: str
    fondo_suave: str
    salas: dict[str, str]


class Lienzo(Estricto):
    proporcion: str
    web_px: tuple[int, int]
    pptx_pulgadas: tuple[float, float]
    margen_px: int
    cuerpo_minimo_px: int
    titular_px: tuple[int, int]


class Diseno(Estricto):
    concepto: str
    tipografia: dict[str, Tipografia]
    colores: Colores
    lienzo: Lienzo


@dataclass(frozen=True)
class Config:
    raiz: Path
    sistema: Sistema
    fuentes: Fuentes
    diseno: Diseno


def _leer_yaml(ruta: Path) -> dict[str, Any]:
    contenido = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    if not isinstance(contenido, dict):
        raise TypeError(f"{ruta} no contiene un diccionario")
    return contenido


def cargar_config(raiz: Path = RAIZ) -> Config:
    carpeta = raiz / "config"
    return Config(
        raiz=raiz,
        sistema=Sistema.model_validate(_leer_yaml(carpeta / "sistema.yaml")),
        fuentes=Fuentes.model_validate(_leer_yaml(carpeta / "fuentes.yaml")),
        diseno=Diseno.model_validate(_leer_yaml(carpeta / "diseno.yaml")),
    )


# Nombres para enseñar. Las claves coinciden con las de sistema.yaml (lo comprueba una prueba).
NOMBRES_SALA: dict[str, str] = {
    "historia": "Historia",
    "geografia": "Geografía",
    "arte": "Arte",
    "ciencia": "Ciencia",
    "literatura": "Literatura",
    "politica": "Política",
    "musica_cine": "Música y cine",
    "deporte": "Deporte",
    "religion": "Religión",
    "sociedad": "Sociedad",
}

NOMBRES_AMBITO: dict[str, str] = {
    "espana": "España",
    "europa": "Europa",
    "america": "América",
    "asia_oceania": "Asia y Oceanía",
    "africa_oriente_medio": "África y Oriente Medio",
    "global": "Global",
}
