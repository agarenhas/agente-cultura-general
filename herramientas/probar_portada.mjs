// Prueba el archivo de la portada en Chrome: búsqueda sin tildes ni mayúsculas y filtros.
//
//   node herramientas/probar_portada.mjs <sitio> <consulta> <id esperado> [<consulta> <id> ...]
//
// Cada par comprueba que la consulta encuentra ese tema. Además comprueba que una
// consulta absurda no encuentra nada y que filtrar por cada ámbito deja solo los suyos.
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const [sitio, ...pares] = process.argv.slice(2);
if (!sitio || pares.length % 2) {
  console.error("Uso: node herramientas/probar_portada.mjs <sitio> <consulta> <id> ...");
  process.exit(2);
}

const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const pagina = await navegador.newPage();
const errores = [];
pagina.on("pageerror", (error) => errores.push(String(error)));
await pagina.goto(pathToFileURL(join(sitio, "index.html")).href);

const visibles = () => pagina.$$eval(".ficha:not([hidden])", (li) => li.map((e) => e.dataset.id));

let fallidas = 0;
async function caso(nombre, funcion) {
  try { await funcion(); console.log(`ok   ${nombre}`); }
  catch (error) { fallidas += 1; console.log(`MAL  ${nombre}\n     ${error.message}`); }
}

const total = (await visibles()).length;
for (let i = 0; i < pares.length; i += 2) {
  const [consulta, esperado] = [pares[i], pares[i + 1]];
  await caso(`«${consulta}» encuentra ${esperado}`, async () => {
    await pagina.fill("#busqueda", consulta);
    const ids = await visibles();
    assert.ok(ids.includes(esperado), `salen ${ids.join(", ") || "ninguno"}`);
    assert.equal((await visibles())[0], (await pagina.$eval("#fichas li", (li) => li.dataset.id)));
  });
}
await caso("una consulta sin sentido no encuentra nada y lo dice", async () => {
  await pagina.fill("#busqueda", "zzqqxx");
  assert.equal((await visibles()).length, 0);
  assert.equal(await pagina.locator("#sin-resultados").isVisible(), true);
});
await caso("vaciar la búsqueda devuelve todo", async () => {
  await pagina.fill("#busqueda", "");
  assert.equal((await visibles()).length, total);
});
const ambitos = await pagina.$$eval("#filtro-ambito option", (o) => o.map((e) => e.value).filter(Boolean));
for (const ambito of ambitos) {
  await caso(`filtro de ámbito ${ambito}`, async () => {
    await pagina.selectOption("#filtro-ambito", ambito);
    const ambitosVisibles = await pagina.$$eval(".ficha:not([hidden])", (li) => li.map((e) => e.dataset.ambito));
    assert.ok(ambitosVisibles.length > 0 && ambitosVisibles.every((a) => a === ambito));
    assert.match(await pagina.textContent("#cuenta"), new RegExp(`^${ambitosVisibles.length} tema`));
  });
}
await pagina.selectOption("#filtro-ambito", "");
await navegador.close();
if (errores.length) { console.log("Errores de JavaScript:\n" + errores.join("\n")); fallidas += 1; }
console.log(fallidas ? `\n${fallidas} casos fallidos` : "\nTodo bien");
process.exit(fallidas ? 1 : 0);
