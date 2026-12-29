"""Une los sorteos puros de `seleccion.py` con los archivos de `datos/`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from cultura.config import Config
from cultura.datos import (
    FilaCatalogo,
    TemaCargado,
    anadir_jsonl,
    cargar_temas,
    crear_slug,
    escribir_catalogo,
    escribir_json,
    leer_catalogo,
    leer_tests,
)
from cultura.modelos import Tema, TestPublicado
from cultura.seleccion import (
    PreguntaBanco,
    TemaPendiente,
    TemaPublicado,
    calcular_semilla,
    sortear_tema,
    sortear_test,
)


@dataclass(frozen=True)
class ResultadoDia:
    tema: Tema
    nuevo: bool  # False si el día ya estaba sorteado


def tema_del_dia(temas: list[TemaCargado], fecha: date) -> Tema | None:
    return next((t.tema for t in temas if t.tema and t.tema.fecha == fecha), None)


def sortear_dia(carpeta_datos: Path, config: Config, fecha: date) -> ResultadoDia:
    """Sortea el tema de `fecha`, crea su carpeta y lo marca como publicado en el catálogo.

    Si el día ya tiene tema, lo devuelve sin volver a sortear: un sorteo no se repite.
    El catálogo y la carpeta cambian juntos, así que van en el mismo commit.
    """
    temas = cargar_temas(carpeta_datos)
    existente = tema_del_dia(temas, fecha)
    if existente is not None:
        return ResultadoDia(existente, nuevo=False)

    ruta_catalogo = carpeta_datos / "catalogo.csv"
    catalogo = leer_catalogo(ruta_catalogo)
    usados = {t.tema.catalogo_id for t in temas if t.tema}
    pendientes = [f for f in catalogo if f.estado == "pendiente" and f.id not in usados]
    publicados = [
        TemaPublicado(t.tema.fecha, t.tema.ambito, t.tema.categoria, t.tema.version_pesos)
        for t in temas
        if t.tema
    ]
    parametros = config.sistema.temas
    resultado = sortear_tema(
        [TemaPendiente(f.id, f.ambito, f.categoria) for f in pendientes],
        publicados,
        parametros.ambitos,
        parametros.categorias,
        parametros.alfa,
        parametros.descanso_categoria_dias,
        fecha,
    )
    fila = next(f for f in pendientes if f.id == resultado.tema_id)
    tema = Tema(
        id=f"{fecha.isoformat()}-{crear_slug(fila.titulo)}",
        numero=max((t.tema.numero for t in temas if t.tema), default=0) + 1,
        fecha=fecha,
        catalogo_id=fila.id,
        titulo=fila.titulo,
        pregunta=fila.pregunta,
        qid=fila.qid,
        ambito=resultado.ambito,
        categoria=resultado.categoria,
        prob_ambito=round(resultado.prob_ambito, 6),
        prob_categoria=round(resultado.prob_categoria, 6),
        semilla=resultado.semilla,
        version_pesos=resultado.version_pesos,
    )
    escribir_json(carpeta_datos / "temas" / tema.id / "tema.json", tema)
    escribir_catalogo(ruta_catalogo, marcar(catalogo, fila.id, "publicado"))
    return ResultadoDia(tema, nuevo=True)


def marcar(
    catalogo: list[FilaCatalogo], tema_id: str, estado: str, motivo: str = ""
) -> list[FilaCatalogo]:
    for fila in catalogo:
        if fila.id == tema_id:
            fila.estado = estado
            fila.motivo = motivo
    return catalogo


def id_semana(fecha: date) -> str:
    anio, semana, _ = fecha.isocalendar()
    return f"{anio}-S{semana:02d}"


def construir_banco(
    temas: list[TemaCargado], tests: list[TestPublicado], fecha: date
) -> list[PreguntaBanco]:
    """Preguntas no retiradas, con las veces que han salido y cuándo fue la última."""
    anteriores = sorted((t for t in tests if t.fecha < fecha), key=lambda t: t.fecha, reverse=True)
    banco = []
    for cargado in temas:
        if cargado.tema is None or cargado.preguntas is None:
            continue
        for pregunta in cargado.preguntas.preguntas:
            if pregunta.retirada:
                continue
            apariciones = [
                i for i, t in enumerate(anteriores, start=1) if pregunta.id in t.preguntas
            ]
            banco.append(
                PreguntaBanco(
                    id=pregunta.id,
                    tema_id=cargado.id,
                    fecha_tema=cargado.tema.fecha,
                    veces=len(apariciones),
                    tests_desde_ultima=min(apariciones, default=None),
                    dificultad=pregunta.dificultad,
                )
            )
    return banco


@dataclass(frozen=True)
class ResultadoTest:
    test: TestPublicado
    nuevo: bool


def generar_test(carpeta_datos: Path, config: Config, fecha: date) -> ResultadoTest:
    """Sortea el test de la semana de `fecha` y lo añade a tests.jsonl."""
    tests = leer_tests(carpeta_datos)
    identificador = id_semana(fecha)
    existente = next((t for t in tests if t.id == identificador), None)
    if existente is not None:
        return ResultadoTest(existente, nuevo=False)
    temas = [t for t in cargar_temas(carpeta_datos) if t.tema and t.tema.fecha < fecha]
    parametros = config.sistema.test
    elegidas = sortear_test(
        construir_banco(temas, tests, fecha),
        fecha,
        n_preguntas=parametros.n_preguntas,
        tau_dias=parametros.tau_dias,
        beta=parametros.beta,
        penalizacion_repeticion=parametros.penalizacion_repeticion,
        tope_por_tema=parametros.tope_por_tema,
        descanso_tests=parametros.descanso_tests,
        cupos=(
            {str(k): v for k, v in parametros.cupos_dificultad.items()}
            if parametros.cupos_dificultad
            else None
        ),
    )
    if not elegidas:
        raise ValueError("el banco no tiene preguntas para este test")
    test = TestPublicado(
        id=identificador, fecha=fecha, semilla=calcular_semilla(fecha, "test"), preguntas=elegidas
    )
    anadir_jsonl(carpeta_datos / "tests.jsonl", test)
    return ResultadoTest(test, nuevo=True)
