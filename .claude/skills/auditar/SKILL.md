---
name: auditar
description: "Estima la tasa real de error con una muestra aleatoria de afirmaciones que comprueba una persona. Úsala una vez al mes o cuando se dude de la calidad de lo publicado."
disable-model-invocation: true
argument-hint: "[tamaño de la muestra, 30 por defecto]"
---

Un modelo que revisa a otro modelo no mide la tasa de error, porque comparten puntos ciegos. Esta auditoría la mide con criterio humano.

1. `python -m cultura auditar --n <tamaño>` saca una muestra aleatoria simple de las afirmaciones publicadas desde la última auditoría. Usa 30 si no se indica otro tamaño.
2. Presenta cada una con su texto y sus enlaces, sin opinar, y pide el veredicto: correcta, incorrecta o dudosa. Ve de diez en diez.
3. Guarda los veredictos en `datos/auditorias.jsonl` y da la proporción de errores con su intervalo de Clopper-Pearson al 95 %. Con 0 errores en 30, la cota superior unilateral al 95 % es del 9,5 %: dilo así, no como «sin errores».
4. Pasa cada error por la skill `corregir` y di si hay un patrón: un tipo de dato, una fuente o una categoría que falle más.

Alcance: con muestreo aleatorio simple y veredictos humanos correctos, el intervalo vale para la tasa de error de lo ya publicado. No lo extrapoles sin más a temas futuros: los errores se agrupan por tema y el intervalo se quedaría corto.
