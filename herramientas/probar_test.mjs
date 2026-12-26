// Prueba la página del test en Chrome contra un servidor de resultados simulado.
//
//   python -m cultura --datos ejemplos/demo construir --salida /tmp/sitio \
//       --url-envio http://127.0.0.1:8765/envio
//   node herramientas/probar_test.mjs /tmp/sitio 2026-S52 [carpeta-de-capturas]
//
// El simulador corrige con clave.json, como el script de Google, y puede responder
// bien, rechazar el envío, no responder o responder sin permitir leer la respuesta.
import { createRequire } from "node:module";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const [sitio, testId, carpetaCapturas] = process.argv.slice(2);
if (!sitio || !testId) {
  console.error("Uso: node herramientas/probar_test.mjs <sitio> <id del test> [capturas]");
  process.exit(2);
}
const PUERTO_WEB = 8764;
const PUERTO_ENVIO = 8765;
const CODIGO = "codigo-de-prueba";
const TIPOS = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png", ".woff2": "font/woff2",
  ".svg": "image/svg+xml", ".pptx": "application/octet-stream" };

// --- Web estática ---
const web = createServer(async (peticion, respuesta) => {
  const ruta = decodeURIComponent(new URL(peticion.url, "http://x").pathname);
  let archivo = normalize(join(sitio, ruta));
  if (!archivo.startsWith(normalize(sitio))) { respuesta.writeHead(403).end(); return; }
  if (ruta.endsWith("/")) archivo = join(archivo, "index.html");
  try {
    const contenido = await readFile(archivo);
    respuesta.writeHead(200, { "Content-Type": TIPOS[extname(archivo)] || "application/octet-stream" });
    respuesta.end(contenido);
  } catch {
    respuesta.writeHead(404).end("no existe");
  }
});

// --- Servidor de resultados simulado ---
const clave = JSON.parse(await readFile(join(sitio, "tests", testId, "clave.json"), "utf-8"));
let modo = "ok";
const recibidos = [];
const envio = createServer((peticion, respuesta) => {
  let cuerpo = "";
  peticion.on("data", (trozo) => { cuerpo += trozo; });
  peticion.on("end", () => {
    if (peticion.method !== "POST") { respuesta.writeHead(405).end(); return; }
    recibidos.push({ modo, cuerpo, tipo: peticion.headers["content-type"] || "", modoFetch: peticion.headers["sec-fetch-mode"] });
    if (modo === "nada") { peticion.socket.destroy(); return; }
    const cabeceras = { "Content-Type": "application/json" };
    if (modo !== "sin-cors") cabeceras["Access-Control-Allow-Origin"] = "*";
    let salida;
    if (modo === "rechazo") {
      salida = { ok: false, motivo: "Este enlace no es el que te enviaron. Pide otro." };
    } else {
      const datos = JSON.parse(cuerpo);
      assert.equal(datos.codigo, CODIGO);
      assert.equal(datos.test, clave.id);
      assert.match(datos.id, /^[0-9a-f-]{36}$/i);
      const porId = new Map(datos.respuestas.map((r) => [r.p, r]));
      const aciertos = clave.preguntas.filter((p) => porId.get(p.id) && porId.get(p.id).r === p.correcta).length;
      salida = { ok: true, aciertos, total: clave.preguntas.length };
    }
    respuesta.writeHead(200, cabeceras);
    respuesta.end(JSON.stringify(salida));
  });
});

await new Promise((listo) => web.listen(PUERTO_WEB, "127.0.0.1", listo));
await new Promise((listo) => envio.listen(PUERTO_ENVIO, "127.0.0.1", listo));
const base = `http://127.0.0.1:${PUERTO_WEB}/tests/${testId}/`;

const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const errores = [];
let fallidas = 0;

async function nuevaPagina(opciones = {}) {
  const contexto = await navegador.newContext({ viewport: { width: 1280, height: 900 }, ...opciones });
  await contexto.grantPermissions(["clipboard-read", "clipboard-write"], { origin: `http://127.0.0.1:${PUERTO_WEB}` }).catch(() => {});
  const pagina = await contexto.newPage();
  pagina.on("pageerror", (error) => errores.push(String(error)));
  pagina.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_|CORS/.test(m.text())) errores.push(m.text()); });
  return { contexto, pagina };
}

async function datosDe(pagina) {
  return pagina.evaluate(() => JSON.parse(document.getElementById("datos-test").textContent));
}

// Responde todo: acierta las `aciertos` primeras, deja una en blanco y falla las demás.
async function responderTodo(pagina, { aciertos, conTeclado = false, enBlanco = -1, capturas = null }) {
  const datos = await datosDe(pagina);
  let esperados = 0;
  for (let i = 0; i < datos.preguntas.length; i += 1) {
    const pregunta = datos.preguntas[i];
    await pagina.locator("#pregunta:not([hidden])").waitFor();
    if (capturas && i === 0) await capturar(pagina, `${capturas}-pregunta`);
    if (i === enBlanco) {
      await pagina.click("[data-accion='en-blanco']");
    } else {
      const elegida = i < aciertos ? pregunta.correcta : (pregunta.correcta + 1) % pregunta.opciones.length;
      if (i < aciertos) esperados += 1;
      if (conTeclado) await pagina.keyboard.press(String(elegida + 1));
      else await pagina.locator(".opcion").nth(elegida).click();
    }
    await pagina.locator("#respuesta:not([hidden])").waitFor();
    if (capturas && i === Math.min(aciertos, datos.preguntas.length - 1)) await capturar(pagina, `${capturas}-respuesta-fallada`);
    if (capturas && i === 0) await capturar(pagina, `${capturas}-respuesta-acertada`);
    if (conTeclado) await pagina.keyboard.press("Enter");
    else await pagina.click("#siguiente");
  }
  await pagina.locator("#resultado:not([hidden])").waitFor();
  return { esperados, total: datos.preguntas.length };
}

async function capturar(pagina, nombre) {
  if (!carpetaCapturas) return;
  await mkdir(carpetaCapturas, { recursive: true });
  await pagina.screenshot({ path: join(carpetaCapturas, `${nombre}.png`), fullPage: true });
}

async function caso(nombre, funcion) {
  try {
    await funcion();
    console.log(`ok   ${nombre}`);
  } catch (error) {
    fallidas += 1;
    console.log(`MAL  ${nombre}\n     ${String(error.stack || error).split("\n").slice(0, 4).join("\n     ")}`);
  }
}

await caso("sin código: no pide nada, se hace con teclado y no envía", async () => {
  const antes = recibidos.length;
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base);
  assert.equal(await pagina.locator("#con-envio").isVisible(), false);
  await capturar(pagina, "escritorio-entrada");
  await pagina.click("#sin-envio button");
  const { esperados, total } = await responderTodo(pagina, { aciertos: 5, conTeclado: true, enBlanco: 7, capturas: "escritorio" });
  assert.equal(await pagina.textContent("#titulo-resultado"), `Has acertado ${esperados} de ${total}`);
  assert.equal(await pagina.locator("#envio").isVisible(), false);
  assert.equal(await pagina.locator(".fallos li").count(), total - esperados);
  assert.match(await pagina.textContent("#fallos"), /La dejaste en blanco/);
  assert.equal(await pagina.locator(".historial li").count(), 1);
  await capturar(pagina, "escritorio-resultado");
  assert.equal(recibidos.length, antes);
  await contexto.close();
});

await caso("con código y servidor que responde: envía el orden original y llega", async () => {
  const antes = recibidos.length;
  modo = "ok";
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?c=${CODIGO}`);
  assert.match(await pagina.textContent("#aviso-envio"), /tu alias y tus respuestas se envían a quien te ha pasado este test/);
  await capturar(pagina, "escritorio-entrada-con-codigo");
  await pagina.click("#con-envio button[type=submit]");
  assert.match(await pagina.textContent("#error-alias"), /alias/);
  await pagina.fill("#alias", "Ana =IMPORTXML()");
  await pagina.click("#con-envio button[type=submit]");
  const { esperados, total } = await responderTodo(pagina, { aciertos: 7, enBlanco: 9 });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado);
  assert.equal(await pagina.getAttribute("#envio", "data-estado"), "recibido");
  const ultimo = recibidos.at(-1);
  assert.equal(recibidos.length, antes + 1);
  assert.equal(ultimo.modoFetch, "cors");
  assert.ok(!/application\/json/.test(ultimo.tipo), "el envío va como texto plano");
  const datos = JSON.parse(ultimo.cuerpo);
  assert.equal(datos.alias, "Ana IMPORTXML");
  assert.equal(datos.respuestas.length, total);
  assert.equal(datos.respuestas[9].r, null);
  assert.ok(datos.respuestas.every((r) => Number.isInteger(r.t) && r.t >= 0));
  // El simulador corrige con la clave en el orden original: si cuadra, el orden está bien traducido.
  const clavePorId = new Map(clave.preguntas.map((p) => [p.id, p.correcta]));
  const corregidas = datos.respuestas.filter((r) => r.r === clavePorId.get(r.p)).length;
  assert.equal(corregidas, esperados);
  assert.equal(await pagina.evaluate(() => localStorage.getItem("cultura:alias")), JSON.stringify("Ana IMPORTXML"));
  await capturar(pagina, "escritorio-resultado-enviado");
  await contexto.close();
});

await caso("servidor que no responde: se guarda, se reintenta y conserva el id", async () => {
  modo = "nada";
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?c=${CODIGO}`);
  await pagina.fill("#alias", "Berta");
  await pagina.click("#con-envio button[type=submit]");
  await responderTodo(pagina, { aciertos: 3 });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado);
  assert.equal(await pagina.getAttribute("#envio", "data-estado"), "fallido");
  assert.equal(await pagina.locator("#reintentar").isVisible(), true);
  await capturar(pagina, "escritorio-resultado-sin-respuesta");
  const pendientes = JSON.parse(await pagina.evaluate(() => localStorage.getItem("cultura:pendientes")));
  assert.equal(pendientes.length, 1);
  const id = pendientes[0].envio.id;
  modo = "ok";
  const antes = recibidos.length;
  await pagina.reload();
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado === "recibido");
  const nuevos = recibidos.slice(antes);
  assert.equal(nuevos.length, 1, "un solo envío al volver");
  assert.equal(JSON.parse(nuevos[0].cuerpo).id, id);
  assert.equal(await pagina.evaluate(() => localStorage.getItem("cultura:pendientes")), "[]");
  await contexto.close();
});

await caso("reintento con el botón: mismo id", async () => {
  modo = "nada";
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?c=${CODIGO}`);
  await pagina.fill("#alias", "Carla");
  await pagina.click("#con-envio button[type=submit]");
  await responderTodo(pagina, { aciertos: 2 });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado === "fallido");
  const primero = JSON.parse(recibidos.at(-1).cuerpo).id;
  modo = "ok";
  await pagina.click("#reintentar");
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado === "recibido");
  assert.equal(JSON.parse(recibidos.at(-1).cuerpo).id, primero);
  await contexto.close();
});

await caso("servidor que rechaza: enseña el motivo", async () => {
  modo = "rechazo";
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?c=otro`);
  await pagina.fill("#alias", "Dani");
  await pagina.click("#con-envio button[type=submit]");
  await responderTodo(pagina, { aciertos: 1 });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado);
  assert.equal(await pagina.getAttribute("#envio", "data-estado"), "rechazado");
  assert.match(await pagina.textContent("#envio-estado"), /Pide otro/);
  await contexto.close();
});

await caso("respuesta que no se puede leer: se repite a ciegas y queda sin confirmar", async () => {
  modo = "sin-cors";
  const antes = recibidos.length;
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?c=${CODIGO}`);
  await pagina.fill("#alias", "Elena");
  await pagina.click("#con-envio button[type=submit]");
  await responderTodo(pagina, { aciertos: 4 });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado);
  assert.equal(await pagina.getAttribute("#envio", "data-estado"), "sin-confirmar");
  const nuevos = recibidos.slice(antes);
  assert.equal(nuevos.length, 2);
  assert.equal(JSON.parse(nuevos[0].cuerpo).id, JSON.parse(nuevos[1].cuerpo).id);
  assert.equal(nuevos[1].modoFetch, "no-cors");
  await contexto.close();
});

await caso("sin url de envío no se envía aunque haya código", async () => {
  // Se simula quitando la dirección de los datos de la página antes de que arranque.
  const antes = recibidos.length;
  const { contexto, pagina } = await nuevaPagina();
  await pagina.route((url) => url.pathname.endsWith(`/tests/${testId}/`), async (ruta) => {
    const original = await ruta.fetch();
    const html = (await original.text()).replace(/"url_envio":"[^"]*"/, '"url_envio":""');
    await ruta.fulfill({ response: original, body: html });
  });
  await pagina.goto(base + `?c=${CODIGO}`);
  assert.equal(await pagina.locator("#con-envio").isVisible(), false);
  await pagina.click("#sin-envio button");
  await responderTodo(pagina, { aciertos: 1 });
  await pagina.waitForTimeout(300);
  assert.equal(recibidos.length, antes);
  await contexto.close();
});

await caso("reto y compartir: enseña la marca y conserva el código", async () => {
  modo = "ok";
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?reto=Ana-5&c=${CODIGO}`);
  assert.match(await pagina.textContent("#reto"), /Ana ha acertado 5 de \d+/);
  await pagina.click("[data-accion='empezar-sin-enviar']");
  await responderTodo(pagina, { aciertos: 6 });
  assert.match(await pagina.textContent("#reto-resultado"), /Has superado la marca de Ana \(5\)/);
  await pagina.click("[data-accion='compartir']");
  await pagina.fill("#nombre-reto", "Fran");
  await pagina.click("[data-accion='copiar-reto']");
  await pagina.waitForFunction(() => document.getElementById("aviso-copiado").textContent);
  const texto = await pagina.evaluate(() => navigator.clipboard.readText().catch(() => document.getElementById("texto-reto").value));
  assert.match(texto, /He acertado 6 de \d+/);
  assert.match(texto, /reto=Fran-6/);
  assert.match(texto, new RegExp(`c=${CODIGO}`));
  await capturar(pagina, "escritorio-compartir");
  await contexto.close();
});

await caso("reto con texto raro: se ignora o se limpia", async () => {
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base + `?reto=${encodeURIComponent("<img src=x onerror=alert(1)>-3")}`);
  const visible = await pagina.locator("#reto").isVisible();
  if (visible) assert.ok(!(await pagina.innerHTML("#reto")).includes("<img"));
  await pagina.goto(base + "?reto=Ana-999");
  assert.equal(await pagina.locator("#reto").isVisible(), false);
  await contexto.close();
});

await caso("el progreso se guarda: al volver ofrece seguir", async () => {
  const { contexto, pagina } = await nuevaPagina();
  await pagina.goto(base);
  await pagina.click("#sin-envio button");
  for (let i = 0; i < 3; i += 1) {
    await pagina.locator(".opcion").first().click();
    await pagina.click("#siguiente");
  }
  await pagina.reload();
  assert.equal(await pagina.locator("#seguir").isVisible(), true);
  assert.match(await pagina.textContent("#seguir-texto"), /pregunta 4 de/);
  await pagina.click("[data-accion='seguir']");
  assert.match(await pagina.textContent("#progreso"), /Pregunta 4 de/);
  await contexto.close();
});

await caso("sin localStorage también funciona", async () => {
  const { contexto, pagina } = await nuevaPagina();
  await contexto.addInitScript(() => {
    Object.defineProperty(window, "localStorage", { get() { throw new Error("bloqueado"); } });
  });
  await pagina.goto(base);
  await pagina.click("#sin-envio button");
  await responderTodo(pagina, { aciertos: 2 });
  assert.equal(await pagina.locator(".historial li").count(), 1);
  await contexto.close();
});

await caso("móvil de 360 px: sin desbordes y opciones grandes", async () => {
  modo = "ok";
  const { contexto, pagina } = await nuevaPagina({ viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await pagina.goto(base + `?c=${CODIGO}`);
  await capturar(pagina, "movil-entrada-con-codigo");
  await pagina.fill("#alias", "Gema");
  await pagina.tap("#con-envio button[type=submit]");
  await pagina.locator("#pregunta:not([hidden])").waitFor();
  const ancho = await pagina.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(ancho <= 360, `la página mide ${ancho} px de ancho`);
  const alturas = await pagina.$$eval(".opcion", (botones) => botones.map((b) => b.getBoundingClientRect().height));
  assert.ok(alturas.every((h) => h >= 56), `opciones de ${alturas.join(", ")} px`);
  await responderTodo(pagina, { aciertos: 6, enBlanco: 8, capturas: "movil" });
  await pagina.waitForFunction(() => document.getElementById("envio").dataset.estado);
  await capturar(pagina, "movil-resultado");
  const anchoFinal = await pagina.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(anchoFinal <= 360, `el resultado mide ${anchoFinal} px de ancho`);
  await contexto.close();
});

await navegador.close();
web.close();
envio.close();
if (errores.length) {
  console.log("Errores de JavaScript:\n" + errores.join("\n"));
  fallidas += 1;
}
console.log(fallidas ? `\n${fallidas} casos fallidos` : "\nTodo bien");
process.exit(fallidas ? 1 : 0);
