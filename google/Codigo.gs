/**
 * Cultura general: correo automático y resultados de los tests.
 *
 * Se pega en una hoja de cálculo de Google, en Extensiones → Apps Script. Hace
 * tres cosas:
 *   1. Cada hora mira si la web ha publicado algo nuevo y lo manda por correo.
 *   2. Recibe las respuestas de los tests, las corrige y las guarda en la hoja.
 *   3. Mantiene el panel de evolución y manda un resumen los lunes.
 *
 * El repositorio es público, así que nada de esto pasa por él: ni direcciones de
 * correo, ni nombres, ni respuestas.
 */

const ZONA = 'Europe/Madrid';
const HORA_MINIMA = 7; // antes de esta hora no se mandan correos
const MAX_CORREOS_POR_REVISION = 3;
const MAX_BYTES_ADJUNTO = 20 * 1024 * 1024; // Google admite 25 MB por mensaje
const MAX_ENVIOS_POR_HORA = 100;
const TESTS_POR_MEDIA = 4;
const DIAS_RECIENTES = 7;
const FILA_TABLAS = 25; // en el panel, los gráficos van encima

/** Columnas de cada hoja de datos, con su formato. */
const TABLAS = {
  resultados: {
    recibido: 'yyyy-mm-dd hh:mm',
    test: '@',
    persona: '@',
    intento: '0',
    aciertos: '0',
    total: '0',
    segundos: '0',
    id_envio: '@',
  },
  respuestas: {
    recibido: 'yyyy-mm-dd hh:mm',
    test: '@',
    persona: '@',
    intento: '0',
    pregunta: '@',
    tema: '@',
    categoria: '@',
    ambito: '@',
    dificultad: '@',
    edad_dias: '0',
    opcion: '@',
    acierto: '0',
    segundos: '0',
    id_envio: '@',
  },
};

const TRAMOS = [
  { nombre: '1 a 7 días', hasta: 7 },
  { nombre: '8 a 30 días', hasta: 30 },
  { nombre: '31 a 90 días', hasta: 90 },
  { nombre: 'Más de 90 días', hasta: Infinity },
];

/** Error que se puede enseñar tal cual a quien hace el test. */
class EnvioRechazado extends Error {}

// ---------------------------------------------------------------------------
// Menú e instalación
// ---------------------------------------------------------------------------

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('Cultura general')
    .addItem('Instalar o cambiar ajustes', 'instalar')
    .addSeparator()
    .addItem('Actualizar el panel', 'actualizarPanel')
    .addItem('Ver el enlace del último test', 'verEnlace')
    .addItem('Mandarme un correo de prueba', 'enviarPrueba')
    .addSeparator()
    .addItem('Borrar los datos de una persona', 'borrarPersona')
    .addToUi();
}

/** Pide los ajustes, crea las hojas y programa las revisiones. */
function instalar() {
  const interfaz = SpreadsheetApp.getUi();
  const propiedades = PropertiesService.getScriptProperties();

  const web = pedir_(
    interfaz,
    'Dirección de la web',
    'Por ejemplo: https://usuario.github.io/cultura-general/',
    propiedades.getProperty('WEB'),
  );
  if (!web) return;
  const destinatarios = pedir_(
    interfaz,
    'Correo que recibirá las presentaciones y los tests',
    'Si son varios, sepáralos con comas.',
    propiedades.getProperty('DESTINATARIOS'),
  );
  if (!destinatarios) return;

  const direccion = normalizarWeb_(web);
  const correos = separarCorreos_(destinatarios);
  if (!direccion || correos.length === 0) {
    interfaz.alert('La web debe empezar por https:// y los correos deben ser válidos. No he cambiado nada.');
    return;
  }

  const libro = SpreadsheetApp.getActiveSpreadsheet();
  libro.setSpreadsheetTimeZone(ZONA);
  Object.keys(TABLAS).forEach((nombre) => prepararHoja_(libro, nombre));

  propiedades.setProperties({
    LIBRO: libro.getId(),
    WEB: direccion,
    DESTINATARIOS: correos.join(','),
    CODIGO: propiedades.getProperty('CODIGO') || Utilities.getUuid().slice(0, 8),
  });

  let novedades = [];
  let aviso = '';
  try {
    novedades = leerNovedades_();
  } catch (error) {
    aviso = '\n\nTodavía no encuentro novedades.json en esa dirección. Comprueba que la web esté publicada.';
  }
  // Lo ya publicado no se manda: el primer correo será el de la próxima novedad.
  if (!propiedades.getProperty('ENVIADOS')) {
    propiedades.setProperty('ENVIADOS', JSON.stringify(novedades.map((novedad) => novedad.id)));
  }

  programar_();
  actualizarPanel();
  interfaz.alert(
    'Listo',
    `Las novedades irán a: ${correos.join(', ')}.\n\nFalta un paso: en Apps Script, Implementar → Nueva implementación → Aplicación web, ejecutada como tú y con acceso para cualquier persona.${aviso}`,
    interfaz.ButtonSet.OK,
  );
}

function programar_() {
  const propias = ['revisarCadaHora', 'enviarResumenSemanal'];
  ScriptApp.getProjectTriggers()
    .filter((activador) => propias.includes(activador.getHandlerFunction()))
    .forEach((activador) => ScriptApp.deleteTrigger(activador));
  ScriptApp.newTrigger('revisarCadaHora').timeBased().everyHours(1).create();
  ScriptApp.newTrigger('enviarResumenSemanal')
    .timeBased()
    .onWeekDay(ScriptApp.WeekDay.MONDAY)
    .atHour(9)
    .inTimezone(ZONA)
    .create();
}

/**
 * Pregunta un valor. En blanco conserva el actual; al cancelar devuelve ''.
 * @param {GoogleAppsScript.Base.Ui} interfaz
 */
function pedir_(interfaz, titulo, ayuda, actual) {
  const nota = actual ? `\n\nAhora: ${actual}\nDéjalo en blanco para no cambiarlo.` : '';
  const respuesta = interfaz.prompt(titulo, ayuda + nota, interfaz.ButtonSet.OK_CANCEL);
  if (respuesta.getSelectedButton() !== interfaz.Button.OK) return '';
  return respuesta.getResponseText().trim() || actual || '';
}

function normalizarWeb_(texto) {
  const web = String(texto).trim();
  if (!/^https:\/\/[^\s/?#]+[^\s?#]*$/.test(web)) return '';
  return web.endsWith('/') ? web : `${web}/`;
}

function separarCorreos_(texto) {
  const correos = String(texto)
    .split(/[,;\s]+/)
    .filter(Boolean);
  return correos.every((correo) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(correo)) ? correos : [];
}

function verEnlace() {
  const ultimo = leerNovedades_()
    .filter((novedad) => novedad.tipo === 'test')
    .pop();
  const texto = ultimo
    ? `Comparte este enlace. Los resultados de quien entre por él llegarán a esta hoja:\n\n${enlaceTest_(ultimo.url)}`
    : 'Todavía no hay ningún test publicado.';
  SpreadsheetApp.getUi().alert(texto);
}

function enviarPrueba() {
  const yo = Session.getEffectiveUser().getEmail();
  const ultima = leerNovedades_().pop();
  if (!ultima) {
    SpreadsheetApp.getUi().alert('La web todavía no tiene nada publicado.');
    return;
  }
  enviarNovedad_(ultima, [yo]);
  SpreadsheetApp.getUi().alert(`Te he mandado la última novedad a ${yo}.`);
}

/** Borra todo lo guardado de una persona, si lo pide. */
function borrarPersona() {
  const interfaz = SpreadsheetApp.getUi();
  const alias = pedir_(interfaz, 'Borrar los datos de una persona', 'Escribe su alias.', '');
  if (!alias) return;
  const clave = clavePersona_(alias);
  let borradas = 0;
  conCerrojo_(() => {
    const libro = libro_();
    Object.keys(TABLAS).forEach((nombre) => {
      const hoja = libro.getSheetByName(nombre);
      const filas = leerTabla_(hoja);
      const quedan = filas.filter((fila) => clavePersona_(fila.persona) !== clave);
      borradas += filas.length - quedan.length;
      if (quedan.length === filas.length) return;
      hoja.getRange(2, 1, filas.length, Object.keys(TABLAS[nombre]).length).clearContent();
      if (quedan.length > 0) anadirFilas_(hoja, nombre, quedan);
    });
  });
  actualizarPanel();
  interfaz.alert(`He borrado ${borradas} filas.`);
}

// ---------------------------------------------------------------------------
// Correo
// ---------------------------------------------------------------------------

/** La llama Google cada hora. */
function revisarCadaHora() {
  let fallo = null;
  try {
    enviarNovedades_(new Date());
  } catch (error) {
    fallo = error; // el panel se actualiza aunque falle el correo
  }
  const propiedades = PropertiesService.getScriptProperties();
  const filas = String(libro_().getSheetByName('respuestas').getLastRow());
  if (filas !== propiedades.getProperty('FILAS_PANEL')) {
    actualizarPanel();
    propiedades.setProperty('FILAS_PANEL', filas);
  }
  if (fallo) throw fallo; // así Google avisa por correo de que algo va mal
}

/** Manda lo que la web haya publicado y no se haya enviado aún. */
function enviarNovedades_(ahora) {
  if (Number(Utilities.formatDate(ahora, ZONA, 'H')) < HORA_MINIMA) return 0;
  return conCerrojo_(() => {
    const propiedades = PropertiesService.getScriptProperties();
    const enviados = JSON.parse(propiedades.getProperty('ENVIADOS') || '[]');
    const pendientes = leerNovedades_().filter((novedad) => !enviados.includes(novedad.id));
    // Si se han acumulado muchas, solo se mandan las últimas.
    const omitidas = pendientes.slice(0, -MAX_CORREOS_POR_REVISION);
    omitidas.forEach((novedad) => enviados.push(novedad.id));
    const elegidas = pendientes.slice(-MAX_CORREOS_POR_REVISION);
    elegidas.forEach((novedad) => {
      enviarNovedad_(novedad, propiedades.getProperty('DESTINATARIOS').split(','));
      enviados.push(novedad.id);
      propiedades.setProperty('ENVIADOS', JSON.stringify(enviados.slice(-60)));
    });
    return elegidas.length;
  });
}

/** @param {string[]} destinatarios */
function enviarNovedad_(novedad, destinatarios) {
  const adjunto = novedad.pptx ? descargarAdjunto_(novedad) : null;
  const correo =
    novedad.tipo === 'test'
      ? correoTest_(novedad, enlaceTest_(novedad.url))
      : correoTema_(novedad, adjunto !== null);
  /** @type {GoogleAppsScript.Mail.MailAdvancedParameters} */
  const mensaje = {
    subject: correo.asunto,
    body: correo.texto,
    htmlBody: correo.html,
    name: 'Cultura general',
  };
  // Con varios destinatarios, nadie ve la dirección de los demás.
  if (destinatarios.length === 1) mensaje.to = destinatarios[0];
  else {
    mensaje.to = Session.getEffectiveUser().getEmail();
    mensaje.bcc = destinatarios.join(',');
  }
  if (adjunto) mensaje.attachments = [adjunto];
  MailApp.sendEmail(mensaje);
}

/** Lista de novedades de la web, de más antigua a más reciente. */
function leerNovedades_() {
  const web = PropertiesService.getScriptProperties().getProperty('WEB');
  const datos = leerJson_(`${web}novedades.json`);
  return datos.elementos
    .filter(
      (novedad) =>
        /^(tema|test):[\w-]+$/.test(novedad.id) &&
        (novedad.tipo === 'tema' || novedad.tipo === 'test') &&
        String(novedad.url).startsWith(web),
    )
    .sort((a, b) => `${a.fecha}${a.id}`.localeCompare(`${b.fecha}${b.id}`));
}

function leerJson_(url) {
  const respuesta = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  if (respuesta.getResponseCode() !== 200) {
    throw new Error(`${url} responde con el código ${respuesta.getResponseCode()}`);
  }
  return JSON.parse(respuesta.getContentText('UTF-8'));
}

/** Descarga el PPTX. Si no se puede, el correo sale igual con el enlace. */
function descargarAdjunto_(novedad) {
  const web = PropertiesService.getScriptProperties().getProperty('WEB');
  if (!String(novedad.pptx).startsWith(web)) return null;
  const respuesta = UrlFetchApp.fetch(novedad.pptx, { muteHttpExceptions: true });
  if (respuesta.getResponseCode() !== 200) return null;
  const archivo = respuesta.getBlob();
  if (archivo.getBytes().length > MAX_BYTES_ADJUNTO) return null;
  return archivo.setName(`${novedad.id.slice('tema:'.length)}.pptx`);
}

function enlaceTest_(url) {
  const codigo = PropertiesService.getScriptProperties().getProperty('CODIGO');
  return `${url}?c=${encodeURIComponent(codigo)}`;
}

function correoTema_(tema, conAdjunto) {
  const cartela = [`Sala de ${tema.sala}`, tema.ambito, `Pieza ${tema.pieza}`].join(' · ');
  const ideas = (tema.resumen || []).slice(0, 3);
  const descarga = conAdjunto
    ? 'El PowerPoint va adjunto.'
    : `<a href="${escapar_(tema.pptx)}" style="color:#14171F">Descargar el PowerPoint</a>`;
  return {
    asunto: `Hoy: ${tema.titulo}`,
    texto: [tema.titulo, cartela, '', ...ideas, '', `Presentación: ${tema.url}`, `PowerPoint: ${tema.pptx}`].join('\n'),
    html: plantilla_({
      color: tema.color,
      cartela,
      titulo: tema.titulo,
      cuerpo: imagen_(tema) + ideas.map((idea) => parrafo_(escapar_(idea))).join(''),
      boton: { texto: 'Ver la presentación', url: tema.url },
      pie: descarga,
    }),
  };
}

function correoTest_(test, enlace) {
  const repaso = test.n_preguntas - test.n_recientes;
  const explicacion =
    repaso > 0
      ? `${test.n_preguntas} preguntas: ${test.n_recientes} de la última semana y ${repaso} de repaso.`
      : `${test.n_preguntas} preguntas de la última semana.`;
  const reenvio =
    'Al terminar, tu alias y tus respuestas le llegan a quien envía este correo. Puedes reenviarlo para que lo haga más gente.';
  return {
    asunto: test.titulo,
    texto: [test.titulo, '', explicacion, reenvio, '', enlace].join('\n'),
    html: plantilla_({
      color: '#14171F',
      cartela: 'Test de la semana',
      titulo: test.titulo,
      cuerpo: parrafo_(escapar_(explicacion)),
      boton: { texto: 'Hacer el test', url: enlace },
      pie: escapar_(reenvio),
    }),
  };
}

function plantilla_({ color, cartela, titulo, cuerpo, boton, pie }) {
  const fondo = /^#[0-9a-f]{6}$/i.test(color) ? color : '#14171F';
  const acceso = boton
    ? `<p style="margin:28px 0"><a href="${escapar_(boton.url)}" style="background:${fondo};color:#FFFFFF;padding:14px 22px;text-decoration:none;font-weight:bold;display:inline-block">${escapar_(boton.texto)}</a></p>`
    : '';
  return `<div style="background:#F4F5F7;padding:24px 12px;font-family:Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;margin:0 auto;background:#FFFFFF;color:#14171F">
<tr><td style="background:${fondo};color:#FFFFFF;padding:32px 28px">
<p style="margin:0 0 12px;font-size:14px">${escapar_(cartela)}</p>
<h1 style="margin:0;font-size:30px;line-height:1.15">${escapar_(titulo)}</h1></td></tr>
<tr><td style="padding:20px 28px 28px;font-size:16px;line-height:1.5">${cuerpo}${acceso}
<p style="margin:0;font-size:14px;color:#5B6472">${pie}</p></td></tr></table></div>`;
}

/** La imagen lleva siempre su crédito: es condición de las licencias libres. */
function imagen_(tema) {
  if (!tema.imagen || !tema.imagen_credito) return '';
  return `<img src="${escapar_(tema.imagen)}" alt="${escapar_(tema.imagen_alt)}" width="544" style="width:100%;height:auto;display:block">
<p style="margin:6px 0 16px;font-size:12px;color:#5B6472">${escapar_(tema.imagen_credito)}</p>`;
}

function parrafo_(html) {
  return `<p style="margin:12px 0">${html}</p>`;
}

function escapar_(texto) {
  const entidades = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  return String(texto ?? '').replace(/[&<>"']/g, (caracter) => entidades[caracter]);
}

// ---------------------------------------------------------------------------
// Resultados
// ---------------------------------------------------------------------------

/** Para comprobar en el navegador que la implementación funciona. */
function doGet() {
  return ContentService.createTextOutput('El servicio de resultados está activo.');
}

/**
 * Recibe un test hecho en la web. Siempre responde con JSON.
 * @param {GoogleAppsScript.Events.DoPost} evento
 */
function doPost(evento) {
  let respuesta;
  try {
    const codigo = PropertiesService.getScriptProperties().getProperty('CODIGO');
    limitarEnvios_();
    respuesta = registrar_(validarEnvio_(evento.postData.contents, codigo), new Date());
  } catch (error) {
    if (!(error instanceof EnvioRechazado)) console.error(error);
    respuesta = {
      ok: false,
      motivo:
        error instanceof EnvioRechazado
          ? error.message
          : 'No se ha podido guardar el resultado. Prueba otra vez dentro de un rato.',
    };
  }
  return ContentService.createTextOutput(JSON.stringify(respuesta)).setMimeType(
    ContentService.MimeType.JSON,
  );
}

/** Freno por si alguien llama a la dirección en bucle. */
function limitarEnvios_() {
  const cache = CacheService.getScriptCache();
  const clave = `envios-${Math.floor(Date.now() / 3600000)}`;
  const cuenta = Number(cache.get(clave) || 0) + 1;
  cache.put(clave, String(cuenta), 3600);
  if (cuenta > MAX_ENVIOS_POR_HORA) {
    throw new EnvioRechazado('Hay demasiados envíos ahora mismo. Prueba dentro de una hora.');
  }
}

/** Comprueba lo que llega de fuera y devuelve solo los campos esperados. */
function validarEnvio_(texto, codigo) {
  if (typeof texto !== 'string' || texto.length > 20000) {
    throw new EnvioRechazado('El envío no es válido.');
  }
  let datos;
  try {
    datos = JSON.parse(texto);
  } catch (error) {
    throw new EnvioRechazado('El envío no es válido.');
  }
  if (!codigo || !datos || datos.codigo !== codigo) {
    throw new EnvioRechazado('Este enlace no es el que te enviaron. Pide otro.');
  }
  const respuestas = Array.isArray(datos.respuestas) ? datos.respuestas : [];
  const valido =
    /^\d{4}-S\d{2}$/.test(datos.test) &&
    /^[0-9a-f-]{36}$/i.test(datos.id) &&
    respuestas.length > 0 &&
    respuestas.length <= 60 &&
    respuestas.every(
      (respuesta) =>
        respuesta &&
        /^[\w-]{3,60}$/.test(respuesta.p) &&
        (respuesta.r === null || (Number.isInteger(respuesta.r) && respuesta.r >= 0 && respuesta.r < 10)),
    );
  if (!valido) throw new EnvioRechazado('El envío no es válido.');

  const alias = limpiarAlias_(datos.alias);
  if (!alias) throw new EnvioRechazado('Escribe un alias con alguna letra.');
  return {
    id: datos.id.toLowerCase(),
    test: datos.test,
    alias,
    respuestas: respuestas.map((respuesta) => ({
      p: respuesta.p,
      r: respuesta.r,
      t: Math.min(Math.max(Math.round(Number(respuesta.t) || 0), 0), 3600),
    })),
  };
}

/**
 * Deja letras, números, espacios, puntos y guiones. Quitar lo demás impide que
 * un alias como «=IMPORTXML(…)» se ejecute como fórmula en la hoja.
 */
function limpiarAlias_(texto) {
  const alias = String(texto ?? '')
    .normalize('NFC')
    .replace(/[^\p{L}\p{N} ._-]/gu, '')
    .replace(/\s+/g, ' ')
    .replace(/^[^\p{L}\p{N}]+/u, '')
    .slice(0, 30)
    .trim();
  return /\p{L}/u.test(alias) ? alias : '';
}

/** «Álvaro», «alvaro» y « ALVARO » son la misma persona. */
function clavePersona_(alias) {
  return limpiarAlias_(alias)
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase();
}

/** Corrige y guarda. Repetir el mismo envío no crea filas nuevas. */
function registrar_(envio, ahora) {
  const clave = leerClave_(envio.test);
  const detalle = corregir_(clave, envio.respuestas);
  return conCerrojo_(() => {
    const libro = libro_();
    const hoja = libro.getSheetByName('resultados');
    const anteriores = leerTabla_(hoja);
    const repetido = anteriores.find((fila) => fila.id_envio === envio.id);
    if (repetido) {
      return { ok: true, aciertos: Number(repetido.aciertos), total: Number(repetido.total) };
    }

    const conocida = anteriores.find((fila) => clavePersona_(fila.persona) === clavePersona_(envio.alias));
    const persona = conocida ? conocida.persona : envio.alias;
    const comun = {
      recibido: ahora,
      test: envio.test,
      persona,
      intento: anteriores.filter((fila) => fila.test === envio.test && fila.persona === persona).length + 1,
      id_envio: envio.id,
    };
    const aciertos = detalle.filter((fila) => fila.acierto === 1).length;
    const segundos = detalle.reduce((suma, fila) => suma + (fila.segundos || 0), 0);

    anadirFilas_(
      libro.getSheetByName('respuestas'),
      'respuestas',
      detalle.map((fila) => ({ ...comun, ...fila })),
    );
    anadirFilas_(hoja, 'resultados', [{ ...comun, aciertos, total: detalle.length, segundos }]);
    return { ok: true, aciertos, total: detalle.length };
  });
}

/** Solucionario que publica la web junto a cada test. */
function leerClave_(test) {
  const cache = CacheService.getScriptCache();
  const guardada = cache.get(`clave-${test}`);
  if (guardada) return JSON.parse(guardada);
  const web = PropertiesService.getScriptProperties().getProperty('WEB');
  const clave = leerJson_(`${web}tests/${test}/clave.json`);
  cache.put(`clave-${test}`, JSON.stringify(clave), 21600);
  return clave;
}

/** La nota se calcula aquí: no se acepta la que diga el navegador. */
function corregir_(clave, respuestas) {
  const elegidas = new Map(respuestas.map((respuesta) => [respuesta.p, respuesta]));
  const publicadas = new Set(clave.preguntas.map((pregunta) => pregunta.id));
  if ([...elegidas.keys()].some((id) => !publicadas.has(id))) {
    throw new EnvioRechazado('Las respuestas no corresponden a este test.');
  }
  return clave.preguntas.map((pregunta) => {
    const elegida = elegidas.get(pregunta.id);
    const enBlanco = !elegida || elegida.r === null;
    return {
      pregunta: pregunta.id,
      tema: pregunta.tema_id,
      categoria: pregunta.categoria,
      ambito: pregunta.ambito,
      dificultad: pregunta.dificultad,
      edad_dias: pregunta.edad_dias,
      opcion: enBlanco ? '' : String(elegida.r),
      acierto: !enBlanco && elegida.r === pregunta.correcta ? 1 : 0,
      segundos: elegida ? elegida.t : 0,
    };
  });
}

// ---------------------------------------------------------------------------
// Evolución
// ---------------------------------------------------------------------------

/**
 * Al cambiar la persona en el panel, se recalcula.
 * @param {GoogleAppsScript.Events.SheetsOnEdit} evento
 */
function onEdit(evento) {
  const celda = evento.range;
  if (celda.getSheet().getName() === 'Panel' && celda.getA1Notation() === 'B1') {
    // Un activador simple solo puede tocar su propia hoja: se usa evento.source.
    dibujarPanel_(evento.source);
  }
}

function actualizarPanel() {
  dibujarPanel_(libro_());
}

/** Solo cuenta el primer intento de cada persona en cada test, sin duplicados. */
function primerosIntentos_(respuestas) {
  const vistas = new Set();
  return respuestas.filter((fila) => {
    const clave = `${fila.id_envio}|${fila.pregunta}`;
    if (Number(fila.intento) !== 1 || vistas.has(clave)) return false;
    vistas.add(clave);
    return true;
  });
}

/**
 * Intervalo de Wilson al 95 % para una proporción. Supone respuestas
 * independientes; con 10 preguntas es muy ancho, y por eso el panel enseña también
 * la media de los últimos tests.
 */
function wilson_(aciertos, total) {
  if (total === 0) return ['', ''];
  const z = 1.959964;
  const p = aciertos / total;
  const centro = p + (z * z) / (2 * total);
  const margen = z * Math.sqrt((p * (1 - p)) / total + (z * z) / (4 * total * total));
  const divisor = 1 + (z * z) / total;
  return [Math.max(0, (centro - margen) / divisor), Math.min(1, (centro + margen) / divisor)];
}

function resumir_(filas) {
  const aciertos = filas.reduce((suma, fila) => suma + Number(fila.acierto), 0);
  return { aciertos, total: filas.length, tasa: filas.length ? aciertos / filas.length : '' };
}

function agrupar_(filas, campo) {
  const grupos = new Map();
  filas.forEach((fila) => {
    const valor = String(fila[campo]);
    if (!grupos.has(valor)) grupos.set(valor, []);
    grupos.get(valor).push(fila);
  });
  return new Map([...grupos].sort(([a], [b]) => a.localeCompare(b)));
}

/**
 * Evolución de una persona, un test por fila. Separa las preguntas de la última
 * semana de las de repaso porque el total no es comparable en el tiempo: según
 * crece el banco entran preguntas más antiguas y el total baja aunque la memoria
 * no cambie.
 */
function calcularEvolucion_(filas) {
  const tests = [...agrupar_(filas, 'test')];
  return tests.map(([test, respuestas], indice) => {
    const recientes = respuestas.filter((fila) => Number(fila.edad_dias) <= DIAS_RECIENTES);
    const repaso = respuestas.filter((fila) => Number(fila.edad_dias) > DIAS_RECIENTES);
    const ultimos = tests.slice(Math.max(0, indice - TESTS_POR_MEDIA + 1), indice + 1);
    const media = resumir_(ultimos.flatMap(([, grupo]) => grupo));
    return [
      test,
      resumir_(respuestas).tasa,
      resumir_(recientes).tasa,
      resumir_(repaso).tasa,
      media.tasa,
      ...wilson_(media.aciertos, media.total),
      respuestas.length,
    ];
  });
}

function calcularMemoria_(filas) {
  return TRAMOS.map((tramo, indice) => {
    const desde = indice === 0 ? -Infinity : TRAMOS[indice - 1].hasta;
    const grupo = resumir_(
      filas.filter((fila) => Number(fila.edad_dias) > desde && Number(fila.edad_dias) <= tramo.hasta),
    );
    return [tramo.nombre, grupo.tasa, ...wilson_(grupo.aciertos, grupo.total), grupo.total];
  });
}

function calcularSalas_(filas) {
  return [...agrupar_(filas, 'categoria')]
    .map(([sala, respuestas]) => [sala, resumir_(respuestas).tasa, respuestas.length])
    .sort((a, b) => a[1] - b[1]);
}

/** Una fila por test y una columna por persona. */
function calcularComparativa_(filas) {
  const personas = [...agrupar_(filas, 'persona').keys()];
  const cuerpo = [...agrupar_(filas, 'test')].map(([test, respuestas]) => {
    const porPersona = agrupar_(respuestas, 'persona');
    return [test, ...personas.map((persona) => resumir_(porPersona.get(persona) || []).tasa)];
  });
  return [['Test', ...personas], ...cuerpo];
}

/** Preguntas que falla casi todo el mundo: pueden estar mal planteadas. */
function calcularDudosas_(filas) {
  return [...agrupar_(filas, 'pregunta')]
    .map(([pregunta, respuestas]) => [pregunta, resumir_(respuestas).tasa, respuestas.length])
    .filter(([, tasa, total]) => total >= 3 && tasa <= 1 / 3)
    .sort((a, b) => a[1] - b[1]);
}

/** @param {GoogleAppsScript.Spreadsheet.Spreadsheet} libro */
function dibujarPanel_(libro) {
  const filas = primerosIntentos_(leerTabla_(libro.getSheetByName('respuestas')));
  const porPersona = agrupar_(filas, 'persona');
  const personas = [...porPersona.keys()];
  const panel = libro.getSheetByName('Panel') || libro.insertSheet('Panel', 0);
  const comparativa = libro.getSheetByName('Comparativa') || libro.insertSheet('Comparativa', 1);

  const selector = panel.getRange('B1');
  const elegida = String(selector.getValue());
  const masActiva = [...porPersona].sort((a, b) => b[1].length - a[1].length).map(([persona]) => persona)[0];
  const persona = porPersona.has(elegida) ? elegida : masActiva;

  limpiar_(panel);
  limpiar_(comparativa);
  panel.getRange('A1').setValue('Persona').setFontWeight('bold');
  if (!persona) {
    panel.getRange('A2').setValue('Todavía no ha llegado ningún resultado.');
    return;
  }
  selector.setDataValidation(
    SpreadsheetApp.newDataValidation().requireValueInList(personas, true).setAllowInvalid(false).build(),
  );
  selector.setValue(persona);
  panel
    .getRange('A2')
    .setValue(
      'Para ver si mejoras, mira «Última semana» y «Repaso» por separado. El total baja los primeros meses porque entran preguntas más antiguas.',
    );

  const suyas = porPersona.get(persona);
  const evolucion = [
    ['Test', 'Total', 'Última semana', 'Repaso', `Media de ${TESTS_POR_MEDIA} tests`, 'Desde', 'Hasta', 'Preguntas'],
    ...calcularEvolucion_(suyas),
  ];
  const memoria = [['Antigüedad', 'Acierto', 'Desde', 'Hasta', 'Preguntas'], ...calcularMemoria_(suyas)];
  const salas = [['Sala', 'Acierto', 'Preguntas'], ...calcularSalas_(suyas)];
  escribir_(panel, 1, evolucion, ['@', '0%', '0%', '0%', '0%', '0%', '0%', '0']);
  escribir_(panel, 10, memoria, ['@', '0%', '0%', '0%', '0']);
  escribir_(panel, 16, salas, ['@', '0%', '0']);
  lineas_(panel, 1, `Evolución de ${persona}`, [
    panel.getRange(FILA_TABLAS, 1, evolucion.length, 1),
    panel.getRange(FILA_TABLAS, 3, evolucion.length, 3),
  ]);
  lineas_(panel, 10, 'Acierto según la antigüedad de la pregunta', [
    panel.getRange(FILA_TABLAS, 10, memoria.length, 2),
  ]);

  const todas = calcularComparativa_(filas);
  escribir_(comparativa, 1, todas, ['@', ...personas.map(() => '0%')]);
  lineas_(comparativa, 1, 'Acierto de cada persona por test', [
    comparativa.getRange(FILA_TABLAS, 1, todas.length, todas[0].length),
  ]);
  const dudosas = [['Preguntas que conviene revisar', 'Acierto', 'Respuestas'], ...calcularDudosas_(filas)];
  escribir_(comparativa, todas[0].length + 2, dudosas, ['@', '0%', '0']);
}

/** @param {GoogleAppsScript.Spreadsheet.Sheet} hoja */
function limpiar_(hoja) {
  hoja.getCharts().forEach((grafico) => hoja.removeChart(grafico));
  hoja.getRange(FILA_TABLAS, 1, hoja.getMaxRows() - FILA_TABLAS + 1, hoja.getMaxColumns()).clearContent();
}

/**
 * @param {GoogleAppsScript.Spreadsheet.Sheet} hoja
 * @param {number} columna
 * @param {any[][]} datos
 * @param {string[]} formatos
 */
function escribir_(hoja, columna, datos, formatos) {
  asegurarTamano_(hoja, FILA_TABLAS + datos.length, columna + formatos.length);
  hoja
    .getRange(FILA_TABLAS, columna, datos.length, formatos.length)
    .setNumberFormats(datos.map((_, indice) => (indice === 0 ? formatos.map(() => '@') : formatos)))
    .setValues(datos);
  hoja.getRange(FILA_TABLAS, columna, 1, formatos.length).setFontWeight('bold');
}

/**
 * @param {GoogleAppsScript.Spreadsheet.Sheet} hoja
 * @param {number} columna
 * @param {string} titulo
 * @param {GoogleAppsScript.Spreadsheet.Range[]} rangos
 */
function lineas_(hoja, columna, titulo, rangos) {
  const grafico = hoja.newChart().asLineChart().setTitle(titulo).setRange(0, 1);
  rangos.forEach((rango) => grafico.addRange(rango));
  hoja.insertChart(
    grafico
      .setNumHeaders(1)
      .setOption('width', 760)
      .setOption('height', 400)
      .setOption('pointSize', 6)
      .setPosition(4, columna, 0, 0)
      .build(),
  );
}

/** La llama Google los lunes. Va solo a ti: lleva datos de otras personas. */
function enviarResumenSemanal() {
  const propiedades = PropertiesService.getScriptProperties();
  const libro = libro_();
  const ahora = new Date();
  const desde = Number(propiedades.getProperty('ULTIMO_RESUMEN') || 0);
  const resultados = leerTabla_(libro.getSheetByName('resultados'));
  const nuevos = resultados.filter((fila) => new Date(fila.recibido).getTime() > desde && Number(fila.intento) === 1);
  if (nuevos.length === 0) return;

  const lineas = nuevos
    .sort((a, b) => b.test.localeCompare(a.test) || b.aciertos / b.total - a.aciertos / a.total)
    .map((fila) => {
      const previos = resultados
        .filter((otra) => otra.persona === fila.persona && Number(otra.intento) === 1 && otra.test < fila.test)
        .sort((a, b) => a.test.localeCompare(b.test))
        .slice(-TESTS_POR_MEDIA);
      return Object.assign({ habitual: textoHabitual_(previos) }, fila);
    });
  const tabla = lineas
    .map(
      (fila) =>
        `<tr>${[fila.test, fila.persona, `${fila.aciertos} de ${fila.total}`, fila.habitual]
          .map((celda) => `<td style="padding:8px 12px 8px 0;border-bottom:1px solid #D9DDE3">${escapar_(celda)}</td>`)
          .join('')}</tr>`,
    )
    .join('');
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: `Resultados: ${nuevos.length === 1 ? '1 test hecho' : `${nuevos.length} tests hechos`}`,
    body: [
      ...lineas.map((fila) => `${fila.test}  ${fila.persona}: ${fila.aciertos} de ${fila.total} (${fila.habitual})`),
      '',
      libro.getUrl(),
    ].join('\n'),
    htmlBody: plantilla_({
      color: '#14171F',
      cartela: 'Resumen de la semana',
      titulo: 'Resultados de los tests',
      cuerpo: `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:15px;margin:12px 0">${tabla}</table>`,
      boton: { texto: 'Ver la evolución', url: libro.getUrl() },
      pie: 'Cuenta el primer intento de cada persona. Con 10 preguntas, una diferencia de uno o dos aciertos puede ser puro azar.',
    }),
    name: 'Cultura general',
  });
  propiedades.setProperty('ULTIMO_RESUMEN', String(ahora.getTime()));
}

function textoHabitual_(previos) {
  if (previos.length === 0) return 'primer test';
  const aciertos = previos.reduce((suma, fila) => suma + Number(fila.aciertos), 0);
  const total = previos.reduce((suma, fila) => suma + Number(fila.total), 0);
  return `antes, ${Math.round((100 * aciertos) / total)} %`;
}

// ---------------------------------------------------------------------------
// Hoja de cálculo
// ---------------------------------------------------------------------------

/**
 * Abre la hoja por su identificador. getActiveSpreadsheet() no está disponible
 * cuando el script se ejecuta como aplicación web, según la documentación.
 */
function libro_() {
  const id = PropertiesService.getScriptProperties().getProperty('LIBRO');
  if (!id) throw new Error('Falta instalar: menú Cultura general → Instalar o cambiar ajustes.');
  return SpreadsheetApp.openById(id);
}

function conCerrojo_(tarea) {
  const cerrojo = LockService.getScriptLock();
  cerrojo.waitLock(20000);
  try {
    const resultado = tarea();
    SpreadsheetApp.flush(); // escribe antes de dejar pasar al siguiente
    return resultado;
  } finally {
    cerrojo.releaseLock();
  }
}

/** @param {GoogleAppsScript.Spreadsheet.Spreadsheet} libro */
function prepararHoja_(libro, nombre) {
  const hoja = libro.getSheetByName(nombre) || libro.insertSheet(nombre);
  const columnas = Object.keys(TABLAS[nombre]);
  hoja.getRange(1, 1, 1, columnas.length).setValues([columnas]).setFontWeight('bold');
  hoja.setFrozenRows(1);
}

/**
 * Filas de una hoja de datos como objetos, con el nombre de cada columna.
 * @param {GoogleAppsScript.Spreadsheet.Sheet} hoja
 * @returns {Record<string, any>[]}
 */
function leerTabla_(hoja) {
  const ultima = hoja.getLastRow();
  if (ultima < 2) return [];
  const valores = hoja.getRange(1, 1, ultima, hoja.getLastColumn()).getValues();
  const columnas = valores[0].map(String);
  return valores
    .slice(1)
    .map((fila) => Object.fromEntries(columnas.map((columna, indice) => [columna, fila[indice]])));
}

/** @param {GoogleAppsScript.Spreadsheet.Sheet} hoja */
function anadirFilas_(hoja, tabla, filas) {
  const columnas = Object.keys(TABLAS[tabla]);
  const formatos = Object.values(TABLAS[tabla]);
  const primera = hoja.getLastRow() + 1;
  asegurarTamano_(hoja, primera + filas.length, columnas.length);
  hoja
    .getRange(primera, 1, filas.length, columnas.length)
    .setNumberFormats(filas.map(() => formatos)) // antes que los valores: '@' evita que un texto acabe en fecha
    .setValues(filas.map((fila) => columnas.map((columna) => fila[columna] ?? '')));
}

/**
 * @param {GoogleAppsScript.Spreadsheet.Sheet} hoja
 * @param {number} filas
 * @param {number} columnas
 */
function asegurarTamano_(hoja, filas, columnas) {
  const faltanFilas = filas - hoja.getMaxRows();
  if (faltanFilas > 0) hoja.insertRowsAfter(hoja.getMaxRows(), faltanFilas + 500);
  const faltanColumnas = columnas - hoja.getMaxColumns();
  if (faltanColumnas > 0) hoja.insertColumnsAfter(hoja.getMaxColumns(), faltanColumnas);
}
