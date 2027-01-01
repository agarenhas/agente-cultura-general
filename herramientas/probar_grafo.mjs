// Prueba en Chrome la página del grafo 3D: que se dibuje, elegir una entidad pulsándola,
// que los nombres no se pisen, girar y acercar la cámara, buscar sin tildes, el enlace con #qid
// y que en un móvil no se desborde.
//
//   node herramientas/probar_grafo.mjs <sitio> <nombre de una entidad con relaciones> [capturas]
import { createRequire } from "node:module";
import assert from "node:assert/strict";
import { servir } from "./servidor.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const [sitio, nombre, capturas] = process.argv.slice(2);
if (!sitio || !nombre) {
  console.error("Uso: node herramientas/probar_grafo.mjs <sitio> <nombre de una entidad> [carpeta de capturas]");
  process.exit(2);
}

const servidor = await servir(sitio);
const pagina = servidor.url + "grafo/";
const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const errores = [];

async function nombresSinSolapes(p) {
  const cajas = await p.$$eval(".etiqueta-nodo:not([hidden]), .etiqueta-tema:not([hidden])", (elementos) =>
    elementos.map((e) => e.getBoundingClientRect()).map((r) => ({ x: r.x, y: r.y, w: r.width, h: r.height }))
  );
  for (let i = 0; i < cajas.length; i++) {
    for (let j = i + 1; j < cajas.length; j++) {
      const [a, b] = [cajas[i], cajas[j]];
      const pisa = a.x < b.x + b.w - 0.5 && b.x < a.x + a.w - 0.5 && a.y < b.y + b.h - 0.5 && b.y < a.y + a.h - 0.5;
      assert.ok(!pisa, `dos nombres se pisan: ${JSON.stringify(a)} y ${JSON.stringify(b)}`);
    }
  }
  return cajas.length;
}

async function esperarQuieta(p) {
  await p.waitForFunction(() => window.grafo3d && !window.grafo3d.vuelo);
  await p.waitForTimeout(300);
}

try {
  const p = await navegador.newPage({ viewport: { width: 1400, height: 900 } });
  p.on("pageerror", (error) => errores.push(error.message));
  p.on("console", (m) => { if (m.type() === "error") errores.push(m.text()); });
  await p.goto(pagina);
  await p.waitForSelector("#escena canvas");
  await esperarQuieta(p);
  assert.equal(await p.locator("#sin-3d").isHidden(), true, "el navegador dibuja en 3D");
  const visibles = await nombresSinSolapes(p);
  assert.ok(visibles > 3, "se ven nombres de entidades y temas");
  if (capturas) await p.locator("#escena").screenshot({ path: `${capturas}/grafo-3d-inicio.png` });

  const id = await p.evaluate((n) => Object.entries(JSON.parse(document.getElementById("datos-grafo").textContent).nodos)
    .find(([, v]) => v.nombre === n)?.[0], nombre);
  assert.ok(id, `hay una entidad «${nombre}»`);
  const punto = await p.evaluate((i) => window.grafo3d.enPantalla(i), id);
  await p.mouse.click(punto.x, punto.y);
  assert.equal(await p.textContent("#ficha h2"), nombre, "al pulsar la esfera, la ficha enseña la entidad");
  const relaciones = await p.locator(".ficha-relaciones li").count();
  assert.ok(relaciones > 0, "la ficha enseña sus relaciones");
  assert.ok((await p.textContent(".ficha-relaciones .frase")).length > 10, "cada relación cita su afirmación");
  const enlace = await p.getAttribute(".ficha-relaciones .de-donde a", "href");
  assert.match(enlace, /^\.\.\/temas\/[^/]+\/(#\/\d+)?$/, "y enlaza a la diapositiva de su tema");
  assert.equal(await p.textContent(".etiqueta-nodo.elegida"), nombre, "el nombre elegido se ve");
  await nombresSinSolapes(p);

  // Girar arrastrando y acercar con la rueda.
  const marco = await p.locator("#escena").boundingBox();
  const centro = { x: marco.x + marco.width / 2, y: marco.y + marco.height / 2 };
  const antes = await p.evaluate(() => window.grafo3d.distancia);
  await p.mouse.move(centro.x + 200, centro.y + 150);
  await p.mouse.down();
  await p.mouse.move(centro.x - 100, centro.y + 60, { steps: 12 });
  await p.mouse.up();
  await p.mouse.wheel(0, -600);
  await p.waitForTimeout(900);
  assert.ok((await p.evaluate(() => window.grafo3d.distancia)) < antes, "la rueda acerca la cámara");
  await nombresSinSolapes(p);
  if (capturas) await p.locator("#escena").screenshot({ path: `${capturas}/grafo-3d-girado.png` });

  // Buscar sin tildes ni mayúsculas.
  await p.click('[data-camara="inicio"]');
  const sinTildes = nombre.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase();
  await p.fill("#buscar", sinTildes.slice(0, Math.max(4, Math.ceil(sinTildes.length / 2))));
  await p.waitForSelector("#sugerencias:not([hidden]) button");
  await p.press("#buscar", "Enter");
  assert.equal(await p.textContent("#ficha h2"), nombre, "la búsqueda no distingue tildes ni mayúsculas");

  await p.goto(pagina + "#" + encodeURIComponent(id));
  await p.reload();
  await esperarQuieta(p);
  assert.equal(await p.textContent("#ficha h2"), nombre, "el enlace con # abre la entidad");

  const movil = await navegador.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  movil.on("pageerror", (error) => errores.push(error.message));
  await movil.goto(pagina);
  await movil.waitForSelector("#escena canvas");
  await esperarQuieta(movil);
  const desborda = await movil.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  assert.equal(desborda, false, "en el móvil no hay desplazamiento lateral");
  await nombresSinSolapes(movil);
  if (capturas) await movil.locator("#escena").screenshot({ path: `${capturas}/grafo-3d-movil.png` });

  assert.deepEqual(errores.filter((e) => !e.includes("GL Driver")), [], "sin errores de JavaScript");
  console.log(`Grafo 3D: ${visibles} nombres sin solapes y ${relaciones} relaciones de «${nombre}», todo correcto.`);
} finally {
  await navegador.close();
  await servidor.cerrar();
}
