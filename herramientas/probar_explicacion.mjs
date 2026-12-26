// Prueba en Chrome el panel «Explicación» de una presentación ya construida.
//
//   node herramientas/probar_explicacion.mjs <sitio> <id del tema>
//
// Comprueba que el panel enseña las notas de la diapositiva actual y cambia al avanzar,
// que en la portada solo sale si tiene notas, que el botón lo cierra y lo recuerda al recargar, y que
// en un móvil en vertical cada explicación aparece bajo su diapositiva.
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const [sitio, temaId] = process.argv.slice(2);
if (!sitio || !temaId) {
  console.error("Uso: node herramientas/probar_explicacion.mjs <sitio> <id del tema>");
  process.exit(2);
}

const pagina = pathToFileURL(join(sitio, "temas", temaId, "index.html")).href;
const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});

async function oculto(p) {
  return p.$eval("#explicacion", (panel) => panel.hidden);
}

try {
  const p = await navegador.newPage({ viewport: { width: 1400, height: 900 } });
  await p.goto(pagina + "#/1");
  await p.waitForTimeout(800);
  const notaPortada = await p.$("#d1 aside.notes");
  assert.equal(await oculto(p), notaPortada === null, "la portada solo muestra panel si tiene notas");

  await p.keyboard.press("ArrowRight");
  await p.waitForTimeout(500);
  const segunda = await p.textContent("#explicacion");
  const esperada = await p.$eval("#d2 aside.notes p:last-child", (nota) => nota.textContent);
  assert.equal(await oculto(p), false, "la segunda diapositiva muestra su explicación");
  assert.equal(segunda, esperada, "el panel enseña las notas de la diapositiva actual");

  await p.keyboard.press("ArrowRight");
  await p.waitForTimeout(500);
  const tercera = await p.$eval("#d3 aside.notes p:last-child", (nota) => nota.textContent);
  assert.equal(await p.textContent("#explicacion"), tercera, "el panel cambia al avanzar");

  await p.click('[data-accion="explicacion"]');
  await p.waitForTimeout(300);
  assert.equal(await oculto(p), true, "el botón cierra el panel");
  await p.reload();
  await p.waitForTimeout(800);
  assert.equal(await oculto(p), true, "el panel sigue cerrado al recargar");
  await p.click('[data-accion="explicacion"]');
  await p.waitForTimeout(300);
  assert.equal(await oculto(p), false, "el botón lo vuelve a abrir");

  const movil = await navegador.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
  await movil.goto(pagina);
  await movil.waitForTimeout(500);
  const visibles = await movil.$$eval("section.d aside.notes", (notas) =>
    notas.filter((nota) => getComputedStyle(nota).display !== "none").length,
  );
  const total = await movil.$$eval("section.d aside.notes", (notas) => notas.length);
  assert.ok(total > 0 && visibles === total, "en el móvil cada explicación se ve bajo su diapositiva");
  console.log(`Explicación: ${total} diapositivas con nota, todo correcto.`);
} finally {
  await navegador.close();
}
