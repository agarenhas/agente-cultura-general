"""Exporta la ontología y el grafo de todos los temas en RDF (Turtle y JSON-LD).

Cada relación se publica dos veces: como tripleta directa, para consultarla sin rodeos, y como
enunciado (rdf:Statement) que dice de qué afirmación verificada sale. La afirmación lleva su
texto, su tema, su diapositiva y sus fuentes, que es lo que necesita un RAG para citar.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from rdflib import RDF, RDFS, SKOS, XSD, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV

from cultura.construir.grafo_web import primera_diapositiva
from cultura.datos import TemaCargado
from cultura.modelos import Entidad, Ontologia

WD = Namespace("http://www.wikidata.org/entity/")
WDT = Namespace("http://www.wikidata.org/prop/direct/")
SCHEMA = Namespace("https://schema.org/")


def espacios(base_url: str) -> tuple[Namespace, str]:
    """El espacio de la ontología y la raíz de los recursos propios."""
    raiz = base_url if base_url.endswith("/") else base_url + "/"
    return Namespace(raiz + "ontologia#"), raiz


def iri_entidad(tema_id: str, entidad: Entidad, raiz: str) -> URIRef:
    """Con qid, la entidad de Wikidata: así se une sola con la de otros temas y con Wikidata."""
    if entidad.qid:
        return WD[entidad.qid]
    return URIRef(f"{raiz}entidad/{tema_id}/{entidad.clave}")


def iri_afirmacion(tema_id: str, afirmacion_id: str, raiz: str) -> URIRef:
    return URIRef(f"{raiz}afirmacion/{tema_id}/{afirmacion_id}")


def _preparar(grafo: Graph, cg: Namespace) -> None:
    for prefijo, espacio in (
        ("cg", cg), ("wd", WD), ("wdt", WDT), ("schema", SCHEMA), ("skos", SKOS),
        ("owl", OWL), ("prov", PROV), ("dcterms", DCTERMS),
    ):
        grafo.bind(prefijo, espacio)


def grafo_ontologia(ontologia: Ontologia, base_url: str) -> Graph:
    """Clases (owl:Class con su padre) y relaciones (owl:ObjectProperty) con su par en Wikidata.

    Dominio y rango van con schema:domainIncludes y schema:rangeIncludes, que admiten varias
    clases sin la semántica de intersección de rdfs:domain. El par de Wikidata es skos:closeMatch:
    se parecen, pero Wikidata no es una ontología OWL.
    """
    cg, _ = espacios(base_url)
    grafo = Graph()
    _preparar(grafo, cg)
    for clase in ontologia.clases:
        sujeto = cg[clase.id]
        grafo.add((sujeto, RDF.type, OWL.Class))
        grafo.add((sujeto, RDFS.label, Literal(clase.etiqueta, lang="es")))
        grafo.add((sujeto, RDFS.comment, Literal(clase.descripcion, lang="es")))
        grafo.add((sujeto, SKOS.closeMatch, WD[clase.wikidata]))
        if clase.padre:
            grafo.add((sujeto, RDFS.subClassOf, cg[clase.padre]))
    for relacion in ontologia.relaciones:
        sujeto = cg[relacion.id]
        grafo.add((sujeto, RDF.type, OWL.ObjectProperty))
        grafo.add((sujeto, RDFS.label, Literal(relacion.etiqueta, lang="es")))
        grafo.add((sujeto, RDFS.comment, Literal(relacion.descripcion, lang="es")))
        if relacion.wikidata:
            grafo.add((sujeto, SKOS.closeMatch, WDT[relacion.wikidata]))
        for clase_id in relacion.dominio:
            grafo.add((sujeto, SCHEMA.domainIncludes, cg[clase_id]))
        for clase_id in relacion.rango:
            grafo.add((sujeto, SCHEMA.rangeIncludes, cg[clase_id]))
    # Vocabulario documental, fijo.
    for nombre, etiqueta in (("Tema", "Tema publicado"), ("Afirmacion", "Afirmación verificada")):
        grafo.add((cg[nombre], RDF.type, OWL.Class))
        grafo.add((cg[nombre], RDFS.label, Literal(etiqueta, lang="es")))
    grafo.add((cg.apareceEn, RDF.type, OWL.ObjectProperty))
    grafo.add((cg.apareceEn, RDFS.label, Literal("aparece en el tema", lang="es")))
    grafo.add((cg.diapositiva, RDF.type, OWL.DatatypeProperty))
    grafo.add((cg.diapositiva, RDFS.label, Literal("primera diapositiva que la muestra", lang="es")))
    return grafo


def grafo_completo(ontologia: Ontologia, temas: Sequence[TemaCargado], base_url: str) -> Graph:
    """Ontología, temas, afirmaciones publicadas con sus fuentes, entidades y relaciones."""
    cg, raiz = espacios(base_url)
    grafo = grafo_ontologia(ontologia, base_url)
    for cargado in temas:
        tema, verificacion, dosier = cargado.tema, cargado.verificacion, cargado.dosier
        if tema is None or verificacion is None or dosier is None or cargado.grafo is None:
            continue
        iri_tema = URIRef(f"{raiz}temas/{tema.id}/")
        grafo.add((iri_tema, RDF.type, cg.Tema))
        grafo.add((iri_tema, DCTERMS.title, Literal(tema.titulo, lang="es")))
        grafo.add((iri_tema, DCTERMS.date, Literal(tema.fecha.isoformat(), datatype=XSD.date)))
        if tema.qid:
            grafo.add((iri_tema, DCTERMS.subject, WD[tema.qid]))

        diapositivas = primera_diapositiva(cargado.presentacion) if cargado.presentacion else {}
        originales = {a.id: a for a in dosier.afirmaciones}
        for afirmacion_id, verificada in verificacion.validas().items():
            iri = iri_afirmacion(tema.id, afirmacion_id, raiz)
            grafo.add((iri, RDF.type, cg.Afirmacion))
            grafo.add((iri, SCHEMA.text, Literal(verificada.texto_final, lang="es")))
            grafo.add((iri, DCTERMS.isPartOf, iri_tema))
            if afirmacion_id in diapositivas:
                grafo.add((iri, cg.diapositiva, Literal(diapositivas[afirmacion_id])))
            original = originales.get(afirmacion_id)
            for fuente in [*(original.fuentes if original else []), *verificada.fuentes_nuevas]:
                grafo.add((iri, DCTERMS.source, URIRef(fuente.url)))

        entidades = {e.clave: e for e in cargado.grafo.entidades}
        for entidad in cargado.grafo.entidades:
            iri = iri_entidad(tema.id, entidad, raiz)
            grafo.add((iri, RDF.type, cg[entidad.clase_efectiva]))
            grafo.add((iri, RDFS.label, Literal(entidad.nombre, lang="es")))
            grafo.add((iri, cg.apareceEn, iri_tema))
        for numero, relacion in enumerate(cargado.grafo.relaciones, start=1):
            origen, destino = entidades.get(relacion.origen), entidades.get(relacion.destino)
            if origen is None or destino is None:
                continue
            sujeto, objeto = iri_entidad(tema.id, origen, raiz), iri_entidad(tema.id, destino, raiz)
            predicado = cg[relacion.tipo]
            grafo.add((sujeto, predicado, objeto))
            enunciado = URIRef(f"{raiz}enunciado/{tema.id}/{numero}")
            grafo.add((enunciado, RDF.type, RDF.Statement))
            grafo.add((enunciado, RDF.subject, sujeto))
            grafo.add((enunciado, RDF.predicate, predicado))
            grafo.add((enunciado, RDF.object, objeto))
            grafo.add((enunciado, PROV.wasDerivedFrom, iri_afirmacion(tema.id, relacion.afirmacion, raiz)))
    return grafo


def escribir_rdf(
    ontologia: Ontologia, temas: Sequence[TemaCargado], base_url: str, carpeta_sitio: Path
) -> None:
    """sitio/datos/: ontologia.ttl, grafo.ttl y grafo.jsonld."""
    destino = carpeta_sitio / "datos"
    destino.mkdir(parents=True, exist_ok=True)
    cg, _ = espacios(base_url)
    grafo_ontologia(ontologia, base_url).serialize(destino / "ontologia.ttl", format="turtle")
    completo = grafo_completo(ontologia, temas, base_url)
    completo.serialize(destino / "grafo.ttl", format="turtle")
    contexto = {
        "cg": str(cg), "wd": str(WD), "wdt": str(WDT), "schema": str(SCHEMA),
        "rdfs": str(RDFS), "skos": str(SKOS), "prov": str(PROV), "dcterms": str(DCTERMS),
        "owl": str(OWL), "@language": "es",
    }
    completo.serialize(destino / "grafo.jsonld", format="json-ld", context=contexto, indent=1)
