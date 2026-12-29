"""Sorteo de temas y de preguntas.

Todo el azar del proyecto vive aquí. Son funciones puras: no leen ni escriben
archivos, y con los mismos datos y la misma fecha devuelven siempre lo mismo.

Temas: urna de masa ponderada (MWUD)
    p_j ∝ max(α·w_j − n_j + i·w_j, 0), con i sorteos previos y n_j del grupo j.
    Se aplica dos veces: primero al ámbito y después a la categoría.
    Supuestos: pesos objetivo fijos mientras no cambie `version_pesos`; ámbito y
    categoría se controlan por separado, así que se garantizan las marginales,
    no la distribución conjunta.
    Limitación: la probabilidad de cada día depende de lo ya sorteado (no es
    i.i.d.). A cambio, las proporciones apenas se desvían del objetivo.
    Ref.: Zhao (2015), Contemporary Clinical Trials, doi:10.1016/j.cct.2015.06.008

Preguntas: muestreo ponderado sin reemplazo
    w_i = (1 + edad_i/τ)^(−β) · δ^(veces_i)
    Con β = 2 y entrada constante de preguntas, la proporción de peso con
    edad ≤ T tiende a T/(T + τ): τ es la mediana de antigüedad del test.
    El peso nunca llega a cero, así que cualquier pregunta puede volver a salir
    una vez pasado el descanso.
    Supuestos: la forma potencial es una elección razonable, no una ley.
    Limitación: sin reemplazo, las probabilidades de inclusión no son
    exactamente proporcionales a w_i cuando el test es grande frente al banco
    (se nota en las primeras semanas).
    Ref.: Efraimidis y Spirakis (2006), doi:10.1016/j.ipl.2005.11.003

    Con cupos por dificultad (p. ej. 8 fáciles, 1 media y 1 difícil) el muestreo
    se hace dentro de cada estrato con las mismas claves: es un muestreo
    estratificado ponderado. Si un estrato no llega a su cupo, se completa con
    las más fáciles que queden. El test sale ordenado de fácil a difícil.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class TemaPendiente:
    """Tema del catálogo que todavía no se ha publicado."""

    id: str
    ambito: str
    categoria: str


@dataclass(frozen=True)
class TemaPublicado:
    """Lo que el sorteo necesita saber de un tema ya sorteado."""

    fecha: date
    ambito: str
    categoria: str
    version_pesos: str


@dataclass(frozen=True)
class ResultadoSorteo:
    """Tema elegido y datos para poder auditar el sorteo."""

    tema_id: str
    ambito: str
    categoria: str
    prob_ambito: float
    prob_categoria: float
    semilla: int
    version_pesos: str


@dataclass(frozen=True)
class PreguntaBanco:
    """Pregunta acumulada en el banco.

    `tests_desde_ultima` vale 1 si salió en el test anterior, 2 si salió en el
    previo a ese, y None si no ha salido nunca.
    """

    id: str
    tema_id: str
    fecha_tema: date
    veces: int = 0
    tests_desde_ultima: int | None = None
    dificultad: str = "media"


ORDEN_DIFICULTAD = {"facil": 0, "media": 1, "dificil": 2}


def calcular_semilla(fecha: date, etiqueta: str) -> int:
    """Semilla reproducible a partir de la fecha y del tipo de sorteo.

    Usa 48 bits para que quepa sin pérdida en un número de JavaScript.
    """
    resumen = hashlib.sha256(f"{etiqueta}|{fecha.isoformat()}".encode()).digest()
    return int.from_bytes(resumen[:6], "big")


def calcular_version_pesos(
    pesos_ambito: Mapping[str, float], pesos_categoria: Mapping[str, float]
) -> str:
    """Huella corta de los pesos.

    Los recuentos de la urna solo usan temas sorteados con la misma huella. Si
    no, al cambiar un peso la urna intentaría corregir todo el pasado y saldría
    el mismo ámbito durante semanas.
    """
    contenido = json.dumps(
        {"ambito": dict(pesos_ambito), "categoria": dict(pesos_categoria)},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(contenido.encode()).hexdigest()[:8]


def probabilidades_urna(
    pesos: Mapping[str, float],
    conteos: Mapping[str, int],
    alfa: float,
    permitidos: Collection[str] | None = None,
) -> dict[str, float]:
    """Probabilidades del siguiente sorteo según la urna de masa ponderada."""
    if alfa <= 0:
        raise ValueError("alfa debe ser positivo")
    if any(peso < 0 for peso in pesos.values()) or sum(pesos.values()) <= 0:
        raise ValueError("los pesos deben ser no negativos y sumar más de cero")

    grupos = list(pesos)
    candidatos = set(grupos if permitidos is None else permitidos) & set(grupos)
    if not candidatos:
        raise ValueError("no hay ningún grupo disponible para sortear")

    total_pesos = sum(pesos.values())
    sorteos_previos = sum(conteos.get(grupo, 0) for grupo in grupos)
    masas = {
        grupo: max(
            (alfa + sorteos_previos) * pesos[grupo] / total_pesos - conteos.get(grupo, 0),
            0.0,
        )
        if grupo in candidatos
        else 0.0
        for grupo in grupos
    }
    suma = sum(masas.values())
    if suma == 0:
        # Todos los candidatos van por delante de su objetivo: se usan sus pesos.
        masas = {g: (pesos[g] if g in candidatos else 0.0) for g in grupos}
        suma = sum(masas.values())
        if suma == 0:
            masas = {g: (1.0 if g in candidatos else 0.0) for g in grupos}
            suma = float(len(candidatos))
    return {grupo: masa / suma for grupo, masa in masas.items()}


def _elegir(probabilidades: Mapping[str, float], generador: np.random.Generator) -> str:
    grupos = list(probabilidades)
    indice = generador.choice(len(grupos), p=[probabilidades[g] for g in grupos])
    return grupos[int(indice)]


def sortear_tema(
    pendientes: Sequence[TemaPendiente],
    publicados: Sequence[TemaPublicado],
    pesos_ambito: Mapping[str, float],
    pesos_categoria: Mapping[str, float],
    alfa: float,
    descanso_categoria_dias: int,
    fecha: date,
) -> ResultadoSorteo:
    """Sortea el tema del día: ámbito, luego categoría y luego un tema al azar.

    Solo cuenta lo publicado antes de `fecha`: repetir la orden el mismo día da
    el mismo tema mientras no cambien el catálogo ni los pesos.
    """
    if not pendientes:
        raise ValueError("no quedan temas pendientes en el catálogo")

    version = calcular_version_pesos(pesos_ambito, pesos_categoria)
    semilla = calcular_semilla(fecha, "tema")
    generador = np.random.default_rng(semilla)
    anteriores = [tema for tema in publicados if tema.fecha < fecha]
    vigentes = [tema for tema in anteriores if tema.version_pesos == version]

    prob_ambitos = probabilidades_urna(
        pesos_ambito,
        Counter(tema.ambito for tema in vigentes),
        alfa,
        permitidos={tema.ambito for tema in pendientes},
    )
    ambito = _elegir(prob_ambitos, generador)

    en_descanso = {
        tema.categoria
        for tema in anteriores
        if (fecha - tema.fecha).days <= descanso_categoria_dias
    }
    disponibles = {tema.categoria for tema in pendientes if tema.ambito == ambito}
    prob_categorias = probabilidades_urna(
        pesos_categoria,
        Counter(tema.categoria for tema in vigentes),
        alfa,
        permitidos=(disponibles - en_descanso) or disponibles,
    )
    categoria = _elegir(prob_categorias, generador)

    candidatos = sorted(
        tema.id for tema in pendientes if tema.ambito == ambito and tema.categoria == categoria
    )
    return ResultadoSorteo(
        tema_id=candidatos[int(generador.integers(len(candidatos)))],
        ambito=ambito,
        categoria=categoria,
        prob_ambito=prob_ambitos[ambito],
        prob_categoria=prob_categorias[categoria],
        semilla=semilla,
        version_pesos=version,
    )


def calcular_pesos_preguntas(
    edades_dias: NDArray[np.float64],
    veces: NDArray[np.float64],
    tau_dias: float,
    beta: float,
    penalizacion_repeticion: float,
) -> NDArray[np.float64]:
    """Peso de cada pregunta según su antigüedad y las veces que ya ha salido."""
    if tau_dias <= 0 or beta <= 0 or not 0 < penalizacion_repeticion <= 1:
        raise ValueError("se exige tau > 0, beta > 0 y 0 < penalización ≤ 1")
    return (1.0 + edades_dias / tau_dias) ** (-beta) * penalizacion_repeticion**veces


def sortear_test(
    banco: Sequence[PreguntaBanco],
    fecha: date,
    n_preguntas: int = 20,
    tau_dias: float = 7.0,
    beta: float = 2.0,
    penalizacion_repeticion: float = 0.5,
    tope_por_tema: int = 3,
    descanso_tests: int = 2,
    cupos: Mapping[str, int] | None = None,
) -> list[str]:
    """Elige las preguntas del test semanal.

    Entran las preguntas de días anteriores a `fecha` que no hayan salido en los
    últimos `descanso_tests` tests. El tope por tema solo se supera si no hay
    preguntas suficientes para llenar el test. Con `cupos`, cuántas de cada
    dificultad; deben sumar `n_preguntas`.
    """
    if cupos is not None and sum(cupos.values()) != n_preguntas:
        raise ValueError("los cupos por dificultad deben sumar n_preguntas")
    aptas = [
        pregunta
        for pregunta in banco
        if pregunta.fecha_tema < fecha
        and (pregunta.tests_desde_ultima is None or pregunta.tests_desde_ultima > descanso_tests)
    ]
    if not aptas:
        return []

    generador = np.random.default_rng(calcular_semilla(fecha, "test"))
    pesos = calcular_pesos_preguntas(
        np.array([(fecha - pregunta.fecha_tema).days for pregunta in aptas], dtype=float),
        np.array([pregunta.veces for pregunta in aptas], dtype=float),
        tau_dias,
        beta,
        penalizacion_repeticion,
    )
    # Efraimidis y Spirakis: quedarse con las mayores claves log(u)/w equivale a
    # extraer una a una, sin reemplazo, con probabilidad proporcional a w.
    claves = np.log1p(-generador.random(len(aptas))) / pesos

    ordenadas = [aptas[int(indice)] for indice in np.argsort(-claves)]
    if cupos is None:
        return _llenar_sin_cupos(ordenadas, n_preguntas, tope_por_tema)
    return _llenar_con_cupos(ordenadas, cupos, n_preguntas, tope_por_tema)


def _llenar_sin_cupos(
    ordenadas: Sequence[PreguntaBanco], n_preguntas: int, tope_por_tema: int
) -> list[str]:
    elegidas: list[str] = []
    sobrantes: list[str] = []
    por_tema: Counter[str] = Counter()
    for pregunta in ordenadas:
        if por_tema[pregunta.tema_id] < tope_por_tema:
            elegidas.append(pregunta.id)
            por_tema[pregunta.tema_id] += 1
        else:
            sobrantes.append(pregunta.id)
        if len(elegidas) == n_preguntas:
            break
    return (elegidas + sobrantes)[:n_preguntas]


def _llenar_con_cupos(
    ordenadas: Sequence[PreguntaBanco],
    cupos: Mapping[str, int],
    n_preguntas: int,
    tope_por_tema: int,
) -> list[str]:
    elegidas: list[PreguntaBanco] = []
    por_tema: Counter[str] = Counter()
    por_dificultad: Counter[str] = Counter()

    def tomar(pregunta: PreguntaBanco) -> None:
        elegidas.append(pregunta)
        por_tema[pregunta.tema_id] += 1
        por_dificultad[pregunta.dificultad] += 1

    for pregunta in ordenadas:
        if (
            por_dificultad[pregunta.dificultad] < cupos.get(pregunta.dificultad, 0)
            and por_tema[pregunta.tema_id] < tope_por_tema
        ):
            tomar(pregunta)
    # Estratos que no llegan: se completa con las más fáciles; el tope por tema,
    # solo si no queda otra.
    restantes = sorted(
        (p for p in ordenadas if p not in elegidas),
        key=lambda p: ORDEN_DIFICULTAD.get(p.dificultad, 1),
    )
    for respetar_tope in (True, False):
        for pregunta in restantes:
            if len(elegidas) == n_preguntas:
                break
            if pregunta in elegidas:
                continue
            if not respetar_tope or por_tema[pregunta.tema_id] < tope_por_tema:
                tomar(pregunta)
    elegidas.sort(key=lambda p: ORDEN_DIFICULTAD.get(p.dificultad, 1))
    return [p.id for p in elegidas[:n_preguntas]]
