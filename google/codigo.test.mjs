// Pruebas del script de Google con servicios simulados. Ejecuta: node --test google/codigo.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { beforeEach, test } from 'node:test';
import vm from 'node:vm';

const CODIGO = readFileSync(new URL('./Codigo.gs', import.meta.url), 'utf8');
const WEB = 'https://ejemplo.github.io/cultura-general/';
const AHORA = new Date('2026-12-28T10:00:00Z');

class Rango {
  constructor(hoja, fila, columna, filas = 1, columnas = 1) {
    if (fila + filas - 1 > hoja.filas || columna + columnas - 1 > hoja.columnas || filas < 1) {
      throw new Error('Las coordenadas del intervalo están fuera de la hoja.');
    }
    Object.assign(this, { hoja, fila, columna, filas, columnas });
  }
  recorrer(accion) {
    for (let i = 0; i < this.filas; i += 1) {
      for (let j = 0; j < this.columnas; j += 1) accion(`${this.fila + i},${this.columna + j}`, i, j);
    }
    return this;
  }
  getValues() {
    const valores = Array.from({ length: this.filas }, () => Array(this.columnas).fill(''));
    this.recorrer((celda, i, j) => (valores[i][j] = this.hoja.celdas.get(celda) ?? ''));
    return valores;
  }
  setValues(valores) {
    assert.equal(valores.length, this.filas);
    valores.forEach((fila) => assert.equal(fila.length, this.columnas));
    return this.recorrer((celda, i, j) => {
      const valor = valores[i][j];
      // Como Google: un texto que empieza por = es una fórmula, y «1-2» sin formato de texto, una fecha.
      if (typeof valor === 'string' && valor.startsWith('=')) throw new Error(`Fórmula inyectada: ${valor}`);
      const esTexto = this.hoja.formatos.get(celda) === '@';
      const final = !esTexto && /^\d+-\d+$/.test(valor) ? new Date(0) : valor;
      if (final === '') this.hoja.celdas.delete(celda);
      else this.hoja.celdas.set(celda, final);
    });
  }
  setNumberFormats(formatos) {
    return this.recorrer((celda, i, j) => this.hoja.formatos.set(celda, formatos[i][j]));
  }
  getValue() { return this.getValues()[0][0]; }
  setValue(valor) { return this.setValues([[valor]]); }
  clearContent() { return this.recorrer((celda) => this.hoja.celdas.delete(celda)); }
  setFontWeight() { return this; }
  setDataValidation(regla) { this.hoja.validacion = regla; return this; }
  getSheet() { return this.hoja; }
  getA1Notation() { return `${String.fromCharCode(64 + this.columna)}${this.fila}`; }
}

class Hoja {
  constructor(nombre) {
    Object.assign(this, { nombre, filas: 1000, columnas: 26, celdas: new Map(), formatos: new Map(), graficos: [] });
  }
  getName() { return this.nombre; }
  getMaxRows() { return this.filas; }
  getMaxColumns() { return this.columnas; }
  extremo(indice) { return Math.max(0, ...[...this.celdas.keys()].map((celda) => Number(celda.split(',')[indice]))); }
  getLastRow() { return this.extremo(0); }
  getLastColumn() { return this.extremo(1); }
  insertRowsAfter(_, n) { this.filas += n; }
  insertColumnsAfter(_, n) { this.columnas += n; }
  setFrozenRows() {}
  getRange(a, b, c, d) {
    if (typeof a !== 'string') return new Rango(this, a, b, c, d);
    return new Rango(this, Number(a.slice(1)), a.charCodeAt(0) - 64);
  }
  getCharts() { return [...this.graficos]; }
  removeChart(grafico) { this.graficos = this.graficos.filter((otro) => otro !== grafico); }
  insertChart(grafico) { this.graficos.push(grafico); }
  newChart() {
    const grafico = { rangos: [] };
    const constructor = new Proxy({}, {
      get: (_, metodo) => (...valores) => {
        if (metodo === 'build') return grafico;
        if (metodo === 'addRange') grafico.rangos.push(valores[0]);
        if (metodo === 'setTitle') [grafico.titulo] = valores;
        return constructor;
      },
    });
    return constructor;
  }
}

class Libro {
  constructor() { this.hojas = []; }
  getId() { return 'libro-1'; }
  getUrl() { return 'https://docs.google.com/spreadsheets/d/libro-1'; }
  setSpreadsheetTimeZone() {}
  getSheetByName(nombre) { return this.hojas.find((hoja) => hoja.nombre === nombre) ?? null; }
  insertSheet(nombre) { this.hojas.push(new Hoja(nombre)); return this.hojas.at(-1); }
}

function crearEntorno() {
  const estado = {
    libro: new Libro(),
    propiedades: new Map(),
    cache: new Map(),
    correos: [],
    avisos: [],
    activadores: [],
    web: new Map(),
    entradas: [WEB, 'destino@ejemplo.org'],
    cerrojos: 0,
  };
  const interfaz = {
    ButtonSet: { OK: 'OK', OK_CANCEL: 'OK_CANCEL' },
    Button: { OK: 'OK', CANCEL: 'CANCEL' },
    prompt: () => {
      const texto = estado.entradas.shift();
      return { getSelectedButton: () => (texto === undefined ? 'CANCEL' : 'OK'), getResponseText: () => texto };
    },
    alert: (...textos) => estado.avisos.push(textos.join(' ')),
  };
  const reloj = (funcion) => {
    const activador = { getHandlerFunction: () => funcion };
    const pasos = new Proxy({}, {
      get: (_, metodo) => () => {
        if (metodo === 'create') { estado.activadores.push(activador); return activador; }
        return pasos;
      },
    });
    return pasos;
  };
  const contexto = vm.createContext({
    console: { error: () => {} },
    SpreadsheetApp: {
      getUi: () => interfaz,
      getActiveSpreadsheet: () => estado.libro,
      openById: (id) => { assert.equal(id, 'libro-1'); return estado.libro; },
      flush: () => {},
      newDataValidation: () => {
        const regla = { requireValueInList: (lista) => { regla.lista = lista; return regla; }, setAllowInvalid: () => regla, build: () => regla };
        return regla;
      },
    },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: (clave) => estado.propiedades.get(clave) ?? null,
        setProperty: (clave, valor) => { assert.ok(String(valor).length < 9000); estado.propiedades.set(clave, String(valor)); },
        setProperties: (valores) => Object.entries(valores).forEach(([clave, valor]) => estado.propiedades.set(clave, valor)),
      }),
    },
    CacheService: { getScriptCache: () => ({ get: (c) => estado.cache.get(c) ?? null, put: (c, v) => estado.cache.set(c, v) }) },
    LockService: {
      getScriptLock: () => ({
        waitLock: () => { assert.equal(estado.cerrojos, 0, 'cerrojo anidado'); estado.cerrojos += 1; },
        releaseLock: () => { estado.cerrojos -= 1; },
      }),
    },
    UrlFetchApp: {
      fetch: (url) => {
        const cuerpo = estado.web.get(url);
        return {
          getResponseCode: () => (cuerpo === undefined ? 404 : 200),
          getContentText: () => JSON.stringify(cuerpo),
          getBlob: () => ({ getBytes: () => ({ length: cuerpo.bytes }), setName(nombre) { this.nombre = nombre; return this; } }),
        };
      },
    },
    MailApp: { sendEmail: (mensaje) => estado.correos.push(mensaje) },
    Session: { getEffectiveUser: () => ({ getEmail: () => 'yo@ejemplo.org' }) },
    ScriptApp: {
      WeekDay: { MONDAY: 'MONDAY' },
      getProjectTriggers: () => [...estado.activadores],
      deleteTrigger: (activador) => { estado.activadores = estado.activadores.filter((otro) => otro !== activador); },
      newTrigger: (funcion) => ({ timeBased: () => reloj(funcion) }),
    },
    Utilities: {
      getUuid: () => 'abcd1234-0000-0000-0000-000000000000',
      formatDate: (fecha, zona) => new Intl.DateTimeFormat('es-ES', { hour: 'numeric', hourCycle: 'h23', timeZone: zona }).format(fecha),
    },
    ContentService: {
      MimeType: { JSON: 'JSON' },
      createTextOutput: (texto) => ({ texto, setMimeType() { return this; } }),
    },
  });
  vm.runInContext(CODIGO, contexto);
  return { ...estado, estado, llamar: (expresion, datos) => { contexto.datos = datos; return vm.runInContext(expresion, contexto); } };
}

const tema = (fecha, extra = {}) => ({
  id: `tema:${fecha}-ejemplo`, tipo: 'tema', fecha, titulo: `Tema <${fecha}>`, resumen: ['Uno', 'Dos', 'Tres'],
  url: `${WEB}temas/${fecha}-ejemplo/`, pptx: `${WEB}temas/${fecha}-ejemplo/ejemplo.pptx`,
  sala: 'Historia', ambito: 'España', pieza: 1, color: '#8A2B1D', ...extra,
});
const publicarNovedades = (entorno, elementos) => entorno.web.set(`${WEB}novedades.json`, { elementos });
const publicarClave = (entorno, id, edades) =>
  entorno.web.set(`${WEB}tests/${id}/clave.json`, {
    id,
    preguntas: edades.map((edad_dias, i) => ({
      id: `${id}-P${i + 1}`, correcta: i % 4, tema_id: `tema-${i}`, categoria: i % 2 ? 'arte' : 'historia',
      ambito: 'espana', dificultad: 'media', edad_dias,
    })),
  });
let contador = 0;
const crearEnvio = (id, aciertos, total, extra = {}) => ({
  codigo: 'abcd1234', test: id, alias: 'Ana', id: `00000000-0000-0000-0000-${String((contador += 1)).padStart(12, '0')}`,
  respuestas: Array.from({ length: total }, (_, i) => ({ p: `${id}-P${i + 1}`, r: i < aciertos ? i % 4 : (i + 1) % 4, t: 5 })),
  ...extra,
});
const enviar = (entorno, datos) =>
  JSON.parse(entorno.llamar('doPost(datos)', { postData: { contents: typeof datos === 'string' ? datos : JSON.stringify(datos) } }).texto);
const filas = (entorno, hoja) => entorno.llamar(`leerTabla_(libro_().getSheetByName('${hoja}'))`);

let entorno;
beforeEach(() => {
  entorno = crearEntorno();
  publicarNovedades(entorno, [tema('2026-12-26')]);
  entorno.llamar('instalar()');
});

test('la instalación crea hojas, código y activadores, y no reenvía lo antiguo', () => {
  assert.deepEqual(entorno.libro.hojas.map((hoja) => hoja.nombre).sort(), ['Comparativa', 'Panel', 'respuestas', 'resultados']);
  assert.equal(entorno.propiedades.get('CODIGO'), 'abcd1234');
  assert.equal(entorno.estado.activadores.length, 2);
  assert.equal(entorno.llamar('enviarNovedades_(datos)', AHORA), 0);
  entorno.estado.entradas.push('', '');
  entorno.llamar('instalar()');
  assert.equal(entorno.estado.activadores.length, 2, 'reinstalar no duplica activadores');
});

test('manda cada novedad una sola vez, con el PowerPoint adjunto', () => {
  const nuevo = tema('2026-12-27');
  publicarNovedades(entorno, [tema('2026-12-26'), nuevo]);
  entorno.web.set(nuevo.pptx, { bytes: 1500000 });
  assert.equal(entorno.llamar('enviarNovedades_(datos)', AHORA), 1);
  assert.equal(entorno.llamar('enviarNovedades_(datos)', AHORA), 0);
  const [correo] = entorno.correos;
  assert.equal(correo.to, 'destino@ejemplo.org');
  assert.equal(correo.attachments[0].nombre, '2026-12-27-ejemplo.pptx');
  assert.match(correo.htmlBody, /Tema &lt;2026-12-27&gt;/);
});

test('si el PowerPoint no se puede adjuntar, el correo sale con el enlace', () => {
  publicarNovedades(entorno, [tema('2026-12-27')]);
  entorno.llamar('enviarNovedades_(datos)', AHORA);
  assert.equal(entorno.correos[0].attachments, undefined);
  assert.match(entorno.correos[0].htmlBody, /Descargar el PowerPoint/);
});

test('no manda nada antes de las siete ni inunda el buzón', () => {
  publicarNovedades(entorno, [20, 21, 22, 23, 24].map((dia) => tema(`2027-01-${dia}`)));
  assert.equal(entorno.llamar('enviarNovedades_(datos)', new Date('2027-01-24T04:30:00Z')), 0);
  assert.equal(entorno.llamar('enviarNovedades_(datos)', new Date('2027-01-24T06:30:00Z')), 3);
  assert.equal(entorno.llamar('enviarNovedades_(datos)', new Date('2027-01-24T07:30:00Z')), 0);
});

test('el correo del test lleva el código y con varios destinatarios usa copia oculta', () => {
  entorno.propiedades.set('DESTINATARIOS', 'a@ejemplo.org,b@ejemplo.org');
  publicarNovedades(entorno, [{ id: 'test:2026-S52', tipo: 'test', fecha: '2026-12-27', titulo: 'Test de la semana 52', url: `${WEB}tests/2026-S52/`, n_preguntas: 20, n_recientes: 11 }]);
  entorno.llamar('enviarNovedades_(datos)', AHORA);
  assert.match(entorno.correos[0].htmlBody, /tests\/2026-S52\/\?c=abcd1234/);
  assert.match(entorno.correos[0].body, /11 de la última semana y 9 de repaso/);
  assert.equal(entorno.correos[0].to, 'yo@ejemplo.org');
  assert.equal(entorno.correos[0].bcc, 'a@ejemplo.org,b@ejemplo.org');
});

test('corrige en el servidor y guarda una fila por respuesta', () => {
  publicarClave(entorno, '2026-S52', Array(20).fill(3));
  assert.deepEqual(enviar(entorno, crearEnvio('2026-S52', 15, 20)), { ok: true, aciertos: 15, total: 20 });
  assert.equal(filas(entorno, 'respuestas').length, 20);
  assert.equal(filas(entorno, 'resultados')[0].segundos, 100);
});

test('repetir el mismo envío no duplica filas y un segundo intento se numera', () => {
  publicarClave(entorno, '2026-S52', Array(5).fill(3));
  const envio = crearEnvio('2026-S52', 4, 5);
  enviar(entorno, envio);
  assert.deepEqual(enviar(entorno, envio), { ok: true, aciertos: 4, total: 5 });
  enviar(entorno, crearEnvio('2026-S52', 5, 5, { alias: ' ANA ' }));
  assert.deepEqual(filas(entorno, 'resultados').map((fila) => `${fila.persona} ${fila.intento}`), ['Ana 1', 'Ana 2']);
  const evolucion = entorno.llamar("calcularEvolucion_(primerosIntentos_(leerTabla_(libro_().getSheetByName('respuestas'))))");
  assert.equal(evolucion[0][1], 0.8, 'en la evolución solo cuenta el primer intento');
});

test('rechaza lo que no cuadra sin guardar nada', () => {
  publicarClave(entorno, '2026-S52', Array(5).fill(3));
  const malos = [
    'no es json', 'null', crearEnvio('2026-S52', 5, 5, { codigo: 'otro' }), crearEnvio('../../x', 5, 5),
    crearEnvio('2026-S52', 5, 5, { alias: '=1+1' }), crearEnvio('2026-S52', 5, 5, { id: 'x' }),
    crearEnvio('2026-S52', 5, 5, { respuestas: [{ p: 'inventada', r: 0, t: 1 }] }), crearEnvio('2026-S53', 5, 5),
  ];
  for (const malo of malos) assert.equal(enviar(entorno, malo).ok, false);
  assert.equal(filas(entorno, 'resultados').length, 0);
});

test('un alias no puede colar fórmulas ni convertirse en fecha', () => {
  publicarClave(entorno, '2026-S52', Array(5).fill(3));
  enviar(entorno, crearEnvio('2026-S52', 5, 5, { alias: '=IMPORTXML("https://x.org";"//a")' }));
  assert.equal(filas(entorno, 'resultados')[0].persona, 'IMPORTXMLhttpsx.orga');
});

test('el intervalo de Wilson coincide con el valor de referencia', () => {
  const [inferior, superior] = entorno.llamar('wilson_(15, 20)');
  assert.ok(Math.abs(inferior - 0.5313) < 5e-4 && Math.abs(superior - 0.8881) < 5e-4);
});

test('la evolución separa lo reciente del repaso y agrupa cuatro tests', () => {
  const edades = [...Array(10).fill(3), ...Array(10).fill(40)];
  ['2026-S52', '2026-S53', '2027-S01', '2027-S02', '2027-S03'].forEach((id, semana) => {
    publicarClave(entorno, id, edades);
    enviar(entorno, crearEnvio(id, 12 + semana, 20)); // acierta todas las recientes y algunas de repaso
  });
  const evolucion = entorno.llamar("calcularEvolucion_(primerosIntentos_(leerTabla_(libro_().getSheetByName('respuestas'))))");
  assert.deepEqual([...evolucion[0].slice(0, 5)], ['2026-S52', 0.6, 1, 0.2, 0.6]);
  assert.equal(evolucion[4][4], (13 + 14 + 15 + 16) / 80);
  entorno.llamar('actualizarPanel()');
  const panel = entorno.libro.getSheetByName('Panel');
  assert.equal(panel.getRange('B1').getValue(), 'Ana');
  assert.equal(panel.graficos.length, 2);
  assert.equal(panel.getRange(30, 1).getValue(), '2027-S03');
});

test('al elegir otra persona, el panel cambia sin tocar servicios con permiso', () => {
  publicarClave(entorno, '2026-S52', Array(5).fill(3));
  enviar(entorno, crearEnvio('2026-S52', 5, 5));
  enviar(entorno, crearEnvio('2026-S52', 2, 5, { alias: 'Bea' }));
  entorno.llamar('actualizarPanel()');
  const panel = entorno.libro.getSheetByName('Panel');
  panel.getRange('B1').setValue('Bea');
  entorno.propiedades.clear(); // un activador simple no debe depender de libro_()
  entorno.llamar('onEdit(datos)', { range: panel.getRange('B1'), source: entorno.libro });
  assert.equal(panel.getRange(26, 2).getValue(), 0.4);
  assert.equal(panel.graficos.length, 2, 'los gráficos se sustituyen, no se acumulan');
});

test('la hoja crece cuando se llena', () => {
  publicarClave(entorno, '2026-S52', Array(20).fill(3));
  for (let i = 0; i < 55; i += 1) enviar(entorno, crearEnvio('2026-S52', 10, 20));
  assert.equal(filas(entorno, 'respuestas').length, 1100);
});

test('hay un límite de envíos por hora', () => {
  publicarClave(entorno, '2026-S52', Array(1).fill(3));
  const respuestas = Array.from({ length: 101 }, () => enviar(entorno, crearEnvio('2026-S52', 1, 1)));
  assert.equal(respuestas.filter((respuesta) => respuesta.ok).length, 100);
});

test('el resumen semanal va solo al dueño y no repite resultados', () => {
  publicarClave(entorno, '2026-S52', Array(4).fill(3));
  publicarClave(entorno, '2026-S53', Array(4).fill(3));
  enviar(entorno, crearEnvio('2026-S52', 2, 4));
  enviar(entorno, crearEnvio('2026-S53', 3, 4));
  entorno.llamar('enviarResumenSemanal()');
  entorno.llamar('enviarResumenSemanal()');
  assert.equal(entorno.correos.length, 1);
  assert.equal(entorno.correos[0].to, 'yo@ejemplo.org');
  assert.match(entorno.correos[0].body, /2026-S53 {2}Ana: 3 de 4 \(antes, 50 %\)/);
});

test('borrar a una persona deja intactas a las demás', () => {
  publicarClave(entorno, '2026-S52', Array(5).fill(3));
  enviar(entorno, crearEnvio('2026-S52', 5, 5, { alias: 'Álvaro' }));
  enviar(entorno, crearEnvio('2026-S52', 2, 5, { alias: 'Bea' }));
  entorno.estado.entradas.push('alvaro');
  entorno.llamar('borrarPersona()');
  assert.deepEqual(filas(entorno, 'resultados').map((fila) => fila.persona), ['Bea']);
  assert.equal(filas(entorno, 'respuestas').length, 5);
});
