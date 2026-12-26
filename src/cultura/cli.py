"""Órdenes de `python -m cultura`."""

from __future__ import annotations

import argparse
import dataclasses
import sys
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from cultura import informes, red, sorteos
from cultura.config import RAIZ, Config, cargar_config
from cultura.datos import PASOS, cargar_temas, leer_ontologia
from cultura.validacion import (
    Fallo,
    lineas_dominios_permitidos,
    validar_ontologia,
    validar_sitio,
    validar_tema,
    validar_todo,
)


def hoy(config: Config) -> date:
    return datetime.now(ZoneInfo(config.sistema.zona_horaria)).date()


def leer_fecha(texto: str | None, config: Config) -> date:
    return date.fromisoformat(texto) if texto else hoy(config)


def mostrar_fallos(fallos: Sequence[Fallo]) -> int:
    for fallo in fallos:
        print(fallo)
    if fallos:
        print(f"\n{len(fallos)} fallos. No se publica.")
        return 1
    print("Validación correcta.")
    return 0


def orden_comprobar_red(args: argparse.Namespace, config: Config) -> int:
    dominios = red.dominios_a_probar(config.fuentes, args.todos)
    pruebas = red.comprobar(dominios)
    for prueba in pruebas:
        print(f"{prueba.estado:<10} {prueba.dominio:<28} {prueba.detalle}")
    malos = [p for p in pruebas if p.estado != "accesible"]
    print(f"\n{len(pruebas) - len(malos)} de {len(pruebas)} dominios responden.")
    if malos:
        print("No responden: " + ", ".join(p.dominio for p in malos))
        return 1
    return 0


def orden_sortear(args: argparse.Namespace, config: Config) -> int:
    resultado = sorteos.sortear_dia(args.datos, config, leer_fecha(args.fecha, config))
    tema = resultado.tema
    if not resultado.nuevo:
        print(f"El día ya estaba sorteado: {tema.id}. No se repite el sorteo.")
    else:
        print(f"Sorteado: {tema.id}")
    print(
        f"  {tema.titulo} · {tema.ambito} (p={tema.prob_ambito:.3f}) · "
        f"{tema.categoria} (p={tema.prob_categoria:.3f}) · semilla {tema.semilla}"
    )
    print(f"  Carpeta: {args.datos / 'temas' / tema.id}")
    return 0


def orden_conexiones(args: argparse.Namespace, config: Config) -> int:
    temas = cargar_temas(args.datos)
    tema = next((t for t in temas if t.id == args.tema), None)
    if tema is None:
        print(f"No existe el tema {args.tema}")
        return 1
    coincidencias = informes.buscar_conexiones(tema, temas)
    if not coincidencias:
        print("Ningún tema anterior comparte entidades con este.")
    for c in coincidencias:
        nombres = ", ".join(f"{clave} {nombre}" for clave, nombre in c.entidades)
        print(f"{c.tema_id} · {c.titulo}\n    comparten: {nombres}")
    return 0


def orden_validar(args: argparse.Namespace, config: Config) -> int:
    if args.sitio:
        return mostrar_fallos(validar_sitio(args.sitio, args.datos, args.base_url))
    if args.tema:
        temas = cargar_temas(args.datos)
        tema = next((t for t in temas if t.id == args.tema), None)
        if tema is None:
            print(f"No existe el tema {args.tema}")
            return 1
        fallos = validar_tema(tema, config, temas, args.hasta)
        if list(PASOS).index(args.hasta) >= list(PASOS).index("grafo"):
            fallos += validar_ontologia(args.datos, temas)  # la puede haber ampliado este tema
        return mostrar_fallos(fallos)
    if args.hasta != "preguntas":
        print("--hasta solo se usa con --tema")
        return 2
    return mostrar_fallos(validar_todo(args.datos, config))


def orden_test(args: argparse.Namespace, config: Config) -> int:
    fecha = leer_fecha(args.fecha, config)
    if fecha.weekday() != 6:
        print(f"Aviso: {fecha} no es domingo.")
    resultado = sorteos.generar_test(args.datos, config, fecha)
    test = resultado.test
    estado = "Generado" if resultado.nuevo else "Ya existía, no se repite el sorteo"
    print(f"{estado}: test {test.id} con {len(test.preguntas)} preguntas (semilla {test.semilla})")
    return 0


def orden_estado(args: argparse.Namespace, config: Config) -> int:
    temas = cargar_temas(args.datos)
    for linea in informes.informe_estado(args.datos, config, temas, config.raiz / "sitio"):
        print(linea)
    return 0


def orden_auditar(args: argparse.Namespace, config: Config) -> int:
    temas = cargar_temas(args.datos)
    semilla, muestra = informes.muestra_auditoria(args.datos, temas, args.n, hoy(config))
    print(f"Muestra de {len(muestra)} afirmaciones (semilla {semilla}).\n")
    for numero, afirmacion in enumerate(muestra, start=1):
        print(f"{numero}. {afirmacion.tema_id} · {afirmacion.id}\n   {afirmacion.texto}")
        for url in afirmacion.urls:
            print(f"   - {url}")
    return 0


def orden_bd(args: argparse.Namespace, config: Config) -> int:
    ruta = config.raiz / "cultura.db"
    informes.crear_bd(ruta, args.datos, cargar_temas(args.datos))
    print(f"Creada {ruta}")
    return 0


def orden_ontologia(args: argparse.Namespace, config: Config) -> int:
    """El vocabulario que pueden usar los grafos, con lo que se usa cada cosa."""
    ontologia = leer_ontologia(args.datos)
    temas = cargar_temas(args.datos)
    print(informes.texto_ontologia(ontologia, [t.grafo for t in temas if t.grafo is not None]))
    return 0


def orden_dominios(args: argparse.Namespace, config: Config) -> int:
    ruta = config.raiz / "config" / "dominios_permitidos.txt"
    ruta.write_text("\n".join(lineas_dominios_permitidos(config.fuentes)) + "\n", encoding="utf-8")
    print(f"Escrito {ruta}")
    return 0


def orden_imagen(args: argparse.Namespace, config: Config) -> int:
    import json

    from cultura.commons import ImagenNoValida, descargar
    from cultura.repositorio import repositorio

    carpeta = args.datos / "temas" / args.tema
    if not (carpeta / "tema.json").exists():
        print(f"No existe el tema {args.tema}")
        return 1
    archivo = f"medios/{args.clave.lower()}.jpg"
    try:
        metadatos = descargar(args.archivo, carpeta / archivo, repositorio())
    except ImagenNoValida as error:
        print(f"No vale: {error}")
        return 1
    entrada = {
        "clave": args.clave,
        "archivo": archivo,
        "alt": args.alt or metadatos.descripcion,
        "autor": metadatos.autor,
        "licencia": metadatos.licencia,
        "enlace": metadatos.enlace,
    }
    print("Guardada. Añade esto a `imagenes` en presentacion.json (revisa el alt):")
    print(json.dumps(entrada, ensure_ascii=False, indent=2))
    return 0


def con_url_envio(config: Config, url_envio: str) -> Config:
    """La misma configuración con otra dirección de envío (para probar con un servidor simulado)."""
    resultados = config.sistema.resultados.model_copy(update={"url_envio": url_envio})
    sistema = config.sistema.model_copy(update={"resultados": resultados})
    return dataclasses.replace(config, sistema=sistema)


def orden_construir(args: argparse.Namespace, config: Config) -> int:
    from cultura.construir import construir_sitio

    if args.url_envio is not None:
        config = con_url_envio(config, args.url_envio)
    return construir_sitio(
        config,
        carpeta_datos=args.datos,
        carpeta_sitio=args.salida,
        base_url=args.base_url,
        solo_tema=args.tema,
        capturas=args.capturas,
    )


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m cultura", description=__doc__)
    parser.add_argument(
        "--datos", type=Path, default=RAIZ / "datos", help="carpeta de datos (por defecto, datos/)"
    )
    ordenes = parser.add_subparsers(dest="orden", required=True)

    p = ordenes.add_parser("comprobar-red", help="¿se puede llegar a las fuentes?")
    p.add_argument("--todos", action="store_true", help="recorre la lista entera")
    p.set_defaults(funcion=orden_comprobar_red)

    p = ordenes.add_parser("sortear", help="sortea el tema del día")
    p.add_argument("--fecha")
    p.set_defaults(funcion=orden_sortear)

    p = ordenes.add_parser("conexiones", help="temas anteriores con entidades comunes")
    p.add_argument("--tema", required=True)
    p.set_defaults(funcion=orden_conexiones)

    p = ordenes.add_parser("validar", help="aplica las reglas de validación")
    p.add_argument("--tema")
    p.add_argument("--hasta", choices=list(PASOS), default="preguntas")
    p.add_argument("--sitio", type=Path, help="valida además un sitio construido (V17)")
    p.add_argument("--base-url", default="./", help="dirección base del sitio, para V17")
    p.set_defaults(funcion=orden_validar)

    p = ordenes.add_parser("construir", help="genera la web y los PPTX en sitio/")
    p.add_argument("--tema", help="solo ese tema (útil para revisar)")
    p.add_argument("--capturas", action="store_true", help="hace capturas con Chrome")
    p.add_argument("--salida", type=Path, default=RAIZ / "sitio")
    p.add_argument(
        "--base-url",
        default="https://ejemplo.invalid/cultura-general/",
        help="dirección absoluta del sitio; en Actions la da configure-pages",
    )
    p.add_argument("--url-envio", help="sustituye resultados.url_envio (solo para pruebas)")
    p.set_defaults(funcion=orden_construir)

    p = ordenes.add_parser("imagen", help="descarga una imagen de Commons con su licencia")
    p.add_argument("--tema", required=True)
    p.add_argument("--clave", required=True, help="I1, I2…")
    p.add_argument("--archivo", required=True, help="título en Commons, p. ej. File:Ejemplo.jpg")
    p.add_argument("--alt", help="texto alternativo")
    p.set_defaults(funcion=orden_imagen)

    p = ordenes.add_parser("test", help="sortea el test de la semana")
    p.add_argument("--fecha")
    p.set_defaults(funcion=orden_test)

    p = ordenes.add_parser("estado", help="reparto real, pendientes y tamaño")
    p.set_defaults(funcion=orden_estado)

    p = ordenes.add_parser("auditar", help="muestra aleatoria de afirmaciones publicadas")
    p.add_argument("--n", type=int, default=30)
    p.set_defaults(funcion=orden_auditar)

    p = ordenes.add_parser("bd", help="crea cultura.db a partir de los JSON")
    p.set_defaults(funcion=orden_bd)

    p = ordenes.add_parser("ontologia", help="clases y relaciones de la ontología y su uso")
    p.set_defaults(funcion=orden_ontologia)

    p = ordenes.add_parser("dominios", help="regenera dominios_permitidos.txt")
    p.set_defaults(funcion=orden_dominios)
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    args = crear_parser().parse_args(argumentos)
    config = cargar_config()
    try:
        codigo: int = args.funcion(args, config)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return codigo
