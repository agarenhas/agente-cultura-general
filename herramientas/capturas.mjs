// Capturas de las páginas construidas, para revisarlas a ojo.
// Uso: node herramientas/capturas.mjs encargo.json
// encargo.json: [{"tipo": "presentacion" | "pagina", "url": "temas/…/index.html", "raiz": "/…/sitio",
//                 "carpeta": "…", "total": 10}]; cada raíz se sirve por HTTP en 127.0.0.1.
// Usa la Playwright instalada en el entorno; si no hay, se puede usar Chrome por su ruta.
import { readFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { servir } from "./servidor.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const encargos = JSON.parse(readFileSync(process.argv[2], "utf8"));
const opciones = process.env.CHROME ? { executablePath: process.env.CHROME } : {};
const navegador = await chromium.launch(opciones);
const escritorio = await navegador.newContext({ viewport: { width: 1600, height: 960 }, reducedMotion: "reduce" });
const movil = await navegador.newContext({
  viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, reducedMotion: "reduce",
});

const servidores = new Map();
for (const raiz of new Set(encargos.map((e) => e.raiz))) servidores.set(raiz, await servir(raiz));

const errores = [];
for (const encargo of encargos) {
  const direccion = servidores.get(encargo.raiz).url + encargo.url;
  mkdirSync(encargo.carpeta, { recursive: true });
  for (const [nombre, contexto] of [["escritorio", escritorio], ["movil", movil]]) {
    const pagina = await contexto.newPage();
    pagina.on("pageerror", (e) => errores.push(`${encargo.url} (${nombre}): ${e.message}`));
    pagina.on("console", (m) => { if (m.type() === "error") errores.push(`${encargo.url} (${nombre}): ${m.text()}`); });
    await pagina.goto(direccion, { waitUntil: "load" });
    if (encargo.url.startsWith("grafo/")) await pagina.waitForTimeout(1500); // que pinte la escena 3D
    await pagina.evaluate(() => document.fonts.ready);
    // En las capturas de cada diapositiva, la barra fija taparía el principio.
    await pagina.addStyleTag({ content: ".lectura .barra { position: static !important; }" });
    if (encargo.tipo === "presentacion" && nombre === "escritorio") {
      for (let i = 0; i < encargo.total; i += 1) {
        await pagina.evaluate((n) => { location.hash = "#/" + n; }, i + 1);
        await pagina.waitForTimeout(400);
        await pagina.screenshot({ path: `${encargo.carpeta}/${nombre}-${String(i + 1).padStart(2, "0")}.png` });
      }
    } else if (encargo.tipo === "presentacion") {
      for (let i = 1; i <= encargo.total; i += 1) {
        await pagina.locator(`#d${i}`).screenshot({ path: `${encargo.carpeta}/${nombre}-${String(i).padStart(2, "0")}.png` });
      }
    } else {
      await pagina.screenshot({ path: `${encargo.carpeta}/${nombre}.png`, fullPage: true });
    }
    await pagina.close();
  }
}
await navegador.close();
for (const servidor of servidores.values()) await servidor.cerrar();
if (errores.length) {
  console.error(errores.join("\n"));
  process.exit(1);
}
