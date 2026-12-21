# Puesta en marcha

## Antes de empezar

1. **Repositorio.** Crea en GitHub un repositorio público llamado `cultura-general` y sube a su raíz el contenido de esta carpeta, incluida `.claude`. GitHub Pages solo es gratis en repositorios públicos.
2. **Pages.** En el repositorio: *Settings → Pages → Source → GitHub Actions*.
3. **Entorno.** En [claude.ai/code](https://claude.ai/code) o en la pestaña Code de la aplicación, crea un entorno cloud llamado `cultura`. En *Network access* elige *Limited*, deja marcado *Allow package managers* y pega en *Allowed domains* el contenido de `config/dominios_permitidos.txt`. Sin esto, los agentes encuentran las fuentes pero no pueden abrirlas. Si el campo no admite la lista entera, elige *Full*: todo funcionará, pero limitarse a esas fuentes quedará en manos de los agentes.

Si quieres otro reparto de temas, cambia los pesos en `config/sistema.yaml` antes de seguir.

## 1. Construir

Abre una sesión cloud con el repositorio y el entorno `cultura`, conecta GitHub si te lo pide, y pega:

```text
Lee CLAUDE.md y docs/ESPECIFICACION.md enteros antes de escribir nada.

Construye el sistema por fases. Trabaja en la rama main y sube cada fase al cerrarla:
1. Modelos, órdenes de `python -m cultura` y reglas de validación con sus pruebas. Integra src/cultura/seleccion.py sin cambiar su lógica. Al cerrarla, ejecuta `python -m cultura comprobar-red --todos` y dime qué dominios no responden.
2. Generador de presentaciones: de un JSON a la versión web y al PPTX.
3. Página del test, con el envío de resultados de la sección 15. Pruébalo con un servidor simulado.
4. Portada, archivo, buscador, `novedades.json`, la clave de cada test y publicación con GitHub Actions.

Prueba con un tema de ejemplo marcado como DEMO que no llegue a publicarse. Al cerrar las fases 2, 3 y 4, abre las páginas en Chrome, haz capturas en escritorio y en móvil, míralas y corrige lo que se vea mal antes de seguir.

Si algo de la especificación es ambiguo o no se puede hacer, pregúntame en lugar de decidirlo tú. Si GitHub rechaza el push de .github/workflows, dame el archivo para que lo suba yo.

Al terminar, dime qué funciona, cómo lo has comprobado y qué queda pendiente.
```

Si agotas el límite de uso a mitad, sigue más tarde en la misma sesión: cada fase cerrada ya está subida.

## 2. Crear el catálogo de temas

```text
Usa el agente curador para crear datos/catalogo.csv como indica la sección 5 de docs/ESPECIFICACION.md. Cuando termine, enséñame los recuentos por ámbito y categoría y 30 temas al azar. Cuando te dé el visto bueno, súbelo a main.
```

## 3. Primer día, con supervisión

```text
Ejecuta la skill diario para hoy, pero detente cuando acabe el verificador y enséñame qué afirmaciones se han confirmado, corregido o descartado, con sus fuentes. Cuando te dé el visto bueno, sigue hasta publicar en main y pásame los enlaces a la presentación y al PPTX.
```

Mira después el consumo en [claude.ai/settings/usage](https://claude.ai/settings/usage). Si es alto para tu plan, cambia `model: opus` por `model: sonnet` en `.claude/agents/verificador.md`, o programa la tarea solo de lunes a viernes.

## Conectar el correo y los resultados

Hazlo después del primer día, con la web ya publicada. Necesitas una cuenta de Google personal: los correos saldrán de ella.

1. Crea una hoja de cálculo nueva en Google Sheets.
2. En *Extensiones → Apps Script*, borra lo que haya, pega entero `google/Codigo.gs` y guarda.
3. Vuelve a la hoja y recárgala. En el menú nuevo, *Cultura general*, elige *Instalar o cambiar ajustes*. La primera vez Google pide permiso y avisa de que la aplicación no está verificada, porque es tuya: entra en la configuración avanzada, continúa y acepta. Después vuelve a elegir la misma opción y escribe la dirección de la web y el correo de destino.
4. En Apps Script, *Implementar → Nueva implementación → Aplicación web*. Ejecutar como: *Yo*. Acceso: *Cualquier persona* (en inglés, *Anyone*; no la opción que exige cuenta de Google). Copia la dirección que acaba en `/exec`.
5. Pégala en `config/sistema.yaml`, en `resultados.url_envio`, y sube el cambio a `main`.
6. Comprueba las dos mitades. Al abrir la dirección `/exec` debe decir «El servicio de resultados está activo». Y en el menú, *Mandarme un correo de prueba* te envía la última novedad solo a ti.

A partir de ahí es automático: cada novedad llega entre las 7 y las 8 de la mañana, o en la hora siguiente a publicarse si es más tarde. Los lunes recibes tú, y solo tú, un resumen con los resultados nuevos. El primer domingo haz el test desde el correo y mira que tu resultado aparezca en la hoja.

**Permisos.** Google pedirá ver y editar tus hojas de cálculo, porque una aplicación web no puede limitarse a una sola; el script solo abre la suya. También enviar correo en tu nombre, sin poder leer tu buzón, y conectarse a internet para leer tu web.

**Datos de otras personas.** La página avisa antes de enviar nada y solo pide un alias. Dos personas con el mismo alias cuentan como una. Si alguien quiere que borres lo suyo, usa *Borrar los datos de una persona*.

**Si cambias el script,** pégalo otra vez y ve a *Implementar → Gestionar implementaciones → Editar → Versión nueva*. Si creas otra implementación, la dirección cambia y los tests ya publicados dejan de enviar.

## 4. Tarea diaria

En la pestaña Code: *Scheduled → New task → Cloud*. Todos los días a las 5:07, con el repositorio, el entorno `cultura` y el modelo Sonnet. Las tareas puestas a una hora en punto pueden empezar tarde, y de madrugada el gasto no compite con tu uso del día. En los conectores, quítalos todos: no hacen falta, y así nada de lo que lea en una web puede llegar a tus otras cuentas.

```text
Ejecuta la skill diario para la fecha de hoy en Europe/Madrid, de principio a fin y sin hacer preguntas.

Trabaja en la rama main y sube el resultado a main, no a una rama claude/. Publica solo si la validación termina sin errores. Si no pasa, deja el trabajo en una rama claude/ y abre una incidencia con gh api explicando el motivo.

Termina con tres líneas: tema y enlace, afirmaciones corregidas o descartadas, e incidencias.
```

## 5. Tarea semanal

Igual que la anterior, los domingos a las 7:07:

```text
Ejecuta la skill test-semanal para la fecha de hoy en Europe/Madrid, de principio a fin y sin hacer preguntas.

Trabaja en la rama main y sube el resultado a main, no a una rama claude/. Publica solo si la validación termina sin errores.

Termina con el enlace al test, la antigüedad de las preguntas elegidas y el mantenimiento que hayas hecho.
```

## 6. Chat con lo aprendido, a partir de unos 50 temas

Antes, para preguntar algo, abre una sesión en el repositorio y escribe `/preguntar` seguido de la pregunta. Para que también puedan preguntar otras personas:

```text
Construye lo que describe la sección 12 de docs/ESPECIFICACION.md.

Primero el índice y la evaluación: compara las cuatro variantes de recuperación con recall@5 y MRR, por separado para preguntas de un tema y para preguntas que cruzan temas, con intervalos por bootstrap agrupado por tema. Enséñame los resultados y tu recomendación sobre el grafo antes de seguir.

Después, la aplicación de Streamlit. Antes de elegir el modelo que redacta las respuestas, pregúntame: necesita una clave de API y tiene coste.
```

## Una vez al mes

`/auditar` saca 30 afirmaciones al azar para que las compruebes tú. Es la única medida de la tasa real de error.
