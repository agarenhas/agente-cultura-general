"""Pruebas de los sorteos. Los umbrales salen de simular el sistema completo."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest
import yaml

from cultura.seleccion import (
    PreguntaBanco,
    TemaPendiente,
    TemaPublicado,
    calcular_pesos_preguntas,
    probabilidades_urna,
    sortear_tema,
    sortear_test,
)

CONFIG = yaml.safe_load(
    (Path(__file__).parents[1] / "config" / "sistema.yaml").read_text(encoding="utf-8")
)
AMBITOS: dict[str, float] = CONFIG["temas"]["ambitos"]
CATEGORIAS: dict[str, float] = CONFIG["temas"]["categorias"]
ALFA: float = CONFIG["temas"]["alfa"]
DESCANSO: int = CONFIG["temas"]["descanso_categoria_dias"]


def crear_catalogo(por_celda: int = 40) -> list[TemaPendiente]:
    return [
        TemaPendiente(f"{ambito}-{categoria}-{i:03d}", ambito, categoria)
        for ambito in AMBITOS
        for categoria in CATEGORIAS
        for i in range(por_celda)
    ]


def simular_temas(
    inicio: date, dias: int, pesos_ambito: dict[str, float] | None = None
) -> list[TemaPublicado]:
    pendientes = {tema.id: tema for tema in crear_catalogo()}
    publicados: list[TemaPublicado] = []
    for desplazamiento in range(dias):
        hoy = inicio + timedelta(days=desplazamiento)
        resultado = sortear_tema(
            list(pendientes.values()),
            publicados,
            pesos_ambito or AMBITOS,
            CATEGORIAS,
            ALFA,
            DESCANSO,
            hoy,
        )
        pendientes.pop(resultado.tema_id)
        publicados.append(
            TemaPublicado(hoy, resultado.ambito, resultado.categoria, resultado.version_pesos)
        )
    return publicados


def test_los_pesos_suman_uno() -> None:
    assert sum(AMBITOS.values()) == pytest.approx(1)
    assert sum(CATEGORIAS.values()) == pytest.approx(1)


def test_espana_es_el_ambito_mas_probable() -> None:
    assert max(AMBITOS, key=AMBITOS.__getitem__) == "espana"


def test_probabilidades_validas_y_sin_grupos_vetados() -> None:
    probabilidades = probabilidades_urna(
        AMBITOS, {"espana": 5, "europa": 1}, ALFA, permitidos={"europa", "america"}
    )
    assert sum(probabilidades.values()) == pytest.approx(1)
    assert probabilidades["espana"] == 0


def test_el_reparto_anual_se_ajusta_al_objetivo() -> None:
    publicados = simular_temas(date(2027, 1, 1), 365)
    for campo, objetivo in (("ambito", AMBITOS), ("categoria", CATEGORIAS)):
        conteos = Counter(getattr(tema, campo) for tema in publicados)
        for grupo, peso in objetivo.items():
            assert abs(conteos[grupo] - 365 * peso) <= 5, (campo, grupo, conteos[grupo])


def test_no_se_repite_la_categoria_de_ayer() -> None:
    publicados = simular_temas(date(2027, 1, 1), 200)
    assert all(a.categoria != b.categoria for a, b in pairwise(publicados))


def test_repetir_el_mismo_dia_da_el_mismo_tema() -> None:
    catalogo = crear_catalogo(3)
    hoy = date(2027, 3, 1)
    primero = sortear_tema(catalogo, [], AMBITOS, CATEGORIAS, ALFA, DESCANSO, hoy)
    segundo = sortear_tema(catalogo, [], AMBITOS, CATEGORIAS, ALFA, DESCANSO, hoy)
    assert primero == segundo


def test_cambiar_los_pesos_no_provoca_rachas() -> None:
    """Tras 200 días al 35 %, subir España al 45 % no debe saturar los siguientes."""
    antes = simular_temas(date(2027, 1, 1), 200)
    nuevos = {**AMBITOS, "espana": 0.45, "europa": 0.20}
    pendientes = {tema.id: tema for tema in crear_catalogo()}
    historial = list(antes)
    for desplazamiento in range(30):
        hoy = date(2027, 1, 1) + timedelta(days=200 + desplazamiento)
        resultado = sortear_tema(
            list(pendientes.values()), historial, nuevos, CATEGORIAS, ALFA, DESCANSO, hoy
        )
        pendientes.pop(resultado.tema_id)
        historial.append(
            TemaPublicado(hoy, resultado.ambito, resultado.categoria, resultado.version_pesos)
        )
    de_espana = sum(tema.ambito == "espana" for tema in historial[200:])
    assert 10 <= de_espana <= 17  # objetivo: 13,5


def crear_banco(hoy: date, dias: int, por_tema: int = 6) -> list[PreguntaBanco]:
    return [
        PreguntaBanco(f"{d}-{i}", f"tema-{d}", hoy - timedelta(days=d))
        for d in range(dias)
        for i in range(por_tema)
    ]


def test_el_peso_baja_con_la_edad_y_nunca_es_cero() -> None:
    pesos = calcular_pesos_preguntas(np.arange(0.0, 3650.0), np.zeros(3650), 7, 2, 0.5)
    assert np.all(np.diff(pesos) < 0)
    assert np.all(pesos > 0)


def test_el_test_respeta_tamano_tope_y_dia_actual() -> None:
    hoy = date(2027, 6, 6)
    banco = crear_banco(hoy, 100)
    elegidas = sortear_test(banco, hoy)
    tema_de = {pregunta.id: pregunta.tema_id for pregunta in banco}
    assert len(elegidas) == len(set(elegidas)) == 20
    assert max(Counter(tema_de[i] for i in elegidas).values()) <= 3
    assert not any(i.startswith("0-") for i in elegidas)


def test_la_mitad_del_test_es_de_la_ultima_semana() -> None:
    """Con tau = 7 y beta = 2, cerca de la mitad del test tiene 7 días o menos."""
    recientes, antiguas = [], []
    for semana in range(300):
        hoy = date(2027, 1, 3) + timedelta(weeks=semana)
        edades = [int(i.split("-")[0]) for i in sortear_test(crear_banco(hoy, 365), hoy)]
        recientes.append(sum(edad <= 7 for edad in edades))
        antiguas.append(sum(edad > 90 for edad in edades))
    assert 9.0 <= np.mean(recientes) <= 11.0
    assert 0.8 <= np.mean(antiguas) <= 1.8


def test_las_recien_usadas_descansan_dos_tests() -> None:
    hoy = date(2027, 6, 6)
    banco = [
        PreguntaBanco(f"{d}-{i}", f"tema-{d}", hoy - timedelta(days=d), 1, 1 if d < 5 else 3)
        for d in range(1, 15)
        for i in range(6)
    ]
    assert all(int(i.split("-")[0]) >= 5 for i in sortear_test(banco, hoy))


def test_con_pocas_preguntas_se_supera_el_tope() -> None:
    hoy = date(2027, 1, 3)
    assert len(sortear_test(crear_banco(hoy, 4), hoy)) == 18  # 3 temas × 6 preguntas


CUPOS = {"facil": 8, "media": 1, "dificil": 1}
MEZCLA_TEMA = ["facil"] * 4 + ["media", "dificil"]


def crear_banco_con_dificultad(hoy: date, dias: int, mezcla: list[str] = MEZCLA_TEMA) -> list[PreguntaBanco]:
    return [
        PreguntaBanco(f"{d}-{i}", f"tema-{d}", hoy - timedelta(days=d), dificultad=nivel)
        for d in range(dias)
        for i, nivel in enumerate(mezcla)
    ]


def test_cupos_por_dificultad_y_orden_de_facil_a_dificil() -> None:
    hoy = date(2027, 6, 6)
    banco = crear_banco_con_dificultad(hoy, 60)
    nivel = {p.id: p.dificultad for p in banco}
    elegidas = sortear_test(banco, hoy, n_preguntas=10, cupos=CUPOS)
    assert [nivel[i] for i in elegidas] == ["facil"] * 8 + ["media", "dificil"]
    assert elegidas == sortear_test(banco, hoy, n_preguntas=10, cupos=CUPOS)  # reproducible


def test_si_faltan_dificiles_se_completa_con_faciles() -> None:
    hoy = date(2027, 6, 6)
    banco = crear_banco_con_dificultad(hoy, 30, ["facil"] * 5 + ["media"])
    nivel = {p.id: p.dificultad for p in banco}
    elegidas = sortear_test(banco, hoy, n_preguntas=10, cupos=CUPOS)
    assert len(elegidas) == 10
    assert [nivel[i] for i in elegidas] == ["facil"] * 9 + ["media"]


def test_los_cupos_suman_el_tamano() -> None:
    with pytest.raises(ValueError):
        sortear_test(crear_banco(date(2027, 1, 3), 10), date(2027, 1, 3), n_preguntas=10,
                     cupos={"facil": 8, "media": 1})


def test_con_cupos_la_mitad_sigue_siendo_de_la_ultima_semana() -> None:
    recientes = []
    for semana in range(200):
        hoy = date(2027, 1, 3) + timedelta(weeks=semana)
        banco = crear_banco_con_dificultad(hoy, 365)
        edades = [int(i.split("-")[0]) for i in sortear_test(banco, hoy, n_preguntas=10, cupos=CUPOS)]
        recientes.append(sum(edad <= 7 for edad in edades))
    assert 4.0 <= np.mean(recientes) <= 6.0
