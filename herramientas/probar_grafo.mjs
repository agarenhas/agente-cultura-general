// Prueba en Chrome la página del grafo: elegir una entidad, buscar sin tildes,
// acercarse, el enlace directo con #qid y que en un móvil no se desborde.
//
//   node herramientas/probar_grafo.mjs <sitio> <nombre de una entidad con relaciones>
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const [sitio, nombre] = process.argv.slice(2);
if (!sitio || !nombre) {
  console.error("Uso: node herramientas/probar_grafo.mjs <sitio> <nombre de una entidad>");
  process.exit(2);
}

const pagina = pathToFileURL(join(sitio, "grafo", "index.html")).href;
const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const errores = [];

try {
  const p = await navegador.newPage({ viewport: { width: 1400, height: 900 } });
  p.on("pageerror", (error) => errores.push(error.message));
  await p.goto(pagina);

  const nodo = p.locator(`.nodo[aria-label="${nombre}"]`);
  assert.equal(await nodo.count(), 1, `hay un nodo «${nombre}»`);
  await nodo.click();
  assert.equal(await p.textContent("#ficha h2"), nombre, "la ficha enseña la entidad elegida");
  const relaciones = await p.locator(".ficha-relaciones li").count();
  assert.ok(relaciones > 0, "la ficha enseña sus relaciones");
  assert.ok((await p.textContent(".ficha-relaciones .frase")).length > 10, "cada relación cita su afirmación");
  const enlace = await p.getAttribute(".ficha-relaciones .de-donde a", "href");
  assert.match(enlace, /^\.\.\/temas\/[^/]+\/(#\/\d+)?$/, "y enlaza a la diapositiva de su tema");
  assert.ok(await p.locator(".nodo.vecino").count() > 0, "los vecinos se resaltan");

  const sinTildes = nombre.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase();
  await p.click('[data-zoom="inicio"]');
  await p.fill("#buscar", sinTildes.slice(0, Math.max(4, Math.ceil(sinTildes.length / 2))));
  await p.waitForSelector("#sugerencias:not([hidden]) button");
  await p.press("#buscar", "Enter");
  assert.equal(await p.textContent("#ficha h2"), nombre, "la búsqueda no distingue tildes ni mayúsculas");

  const antes = await p.getAttribute("#lienzo-grafo", "viewBox");
  await p.click('[data-zoom="acercar"]');
  assert.notEqual(await p.getAttribute("#lienzo-grafo", "viewBox"), antes, "el botón acerca");

  const id = await nodo.getAttribute("data-id");
  await p.goto(pagina + "#" + encodeURIComponent(id));
  await p.reload();
  assert.equal(await p.textContent("#ficha h2"), nombre, "el enlace con # abre la entidad");

  const movil = await navegador.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  movil.on("pageerror", (error) => errores.push(error.message));
  await movil.goto(pagina);
  const desborda = await movil.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  assert.equal(desborda, false, "en el móvil no hay desplazamiento lateral");

  assert.deepEqual(errores, [], "sin errores de JavaScript");
  console.log(`Grafo: ${relaciones} relaciones de «${nombre}», todo correcto.`);
} finally {
  await navegador.close();
}
