// Servidor estático mínimo para las pruebas: los módulos de JavaScript (el grafo 3D) no se
// cargan desde file://. Solo escucha en 127.0.0.1 y no sale de la carpeta que se le da.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize, resolve, sep } from "node:path";

const TIPOS = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg", ".webp": "image/webp", ".woff2": "font/woff2", ".pptx":
  "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".ttl": "text/turtle",
  ".jsonld": "application/ld+json", ".txt": "text/plain; charset=utf-8",
};

export async function servir(carpeta) {
  const raiz = resolve(carpeta);
  const servidor = createServer(async (peticion, respuesta) => {
    try {
      let ruta = decodeURIComponent(new URL(peticion.url, "http://x").pathname);
      if (ruta.endsWith("/")) ruta += "index.html";
      const archivo = normalize(join(raiz, ruta));
      if (archivo !== raiz && !archivo.startsWith(raiz + sep)) throw new Error("fuera");
      const contenido = await readFile(archivo);
      respuesta.writeHead(200, { "content-type": TIPOS[extname(archivo)] ?? "application/octet-stream" });
      respuesta.end(contenido);
    } catch {
      respuesta.writeHead(404);
      respuesta.end();
    }
  });
  await new Promise((listo) => servidor.listen(0, "127.0.0.1", listo));
  const { port } = servidor.address();
  return { url: `http://127.0.0.1:${port}/`, cerrar: () => new Promise((hecho) => servidor.close(hecho)) };
}
