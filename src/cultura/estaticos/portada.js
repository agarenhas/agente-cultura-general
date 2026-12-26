// Archivo de la portada: filtro por sala y ámbito y búsqueda con MiniSearch, sin tildes ni mayúsculas.
(function () {
  "use strict";

  const fichas = JSON.parse(document.getElementById("datos-archivo").textContent);
  const lista = document.getElementById("fichas");
  const busqueda = document.getElementById("busqueda");
  const sala = document.getElementById("filtro-sala");
  const ambito = document.getElementById("filtro-ambito");
  const cuenta = document.getElementById("cuenta");
  const vacio = document.getElementById("sin-resultados");
  const elementos = new Map(Array.from(lista.children, (li) => [li.dataset.id, li]));
  const ordenOriginal = Array.from(lista.children);

  const normalizar = (texto) => texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

  let indice = null;
  if (typeof window.MiniSearch === "function") {
    indice = new window.MiniSearch({
      fields: ["titulo", "pregunta", "gancho", "texto", "nombre_sala", "nombre_ambito"],
      storeFields: [],
      processTerm: (termino) => normalizar(termino),
      searchOptions: {
        boost: { titulo: 3, pregunta: 2 },
        prefix: true,
        fuzzy: (termino) => (termino.length > 4 ? 0.2 : false),
        combineWith: "AND",
      },
    });
    indice.addAll(fichas);
  }

  // Sin MiniSearch se busca por subcadena, también sin tildes.
  function buscarSinIndice(consulta) {
    const palabras = normalizar(consulta).split(/\s+/).filter(Boolean);
    return fichas
      .filter((f) => {
        const texto = normalizar([f.titulo, f.pregunta, f.gancho, f.texto, f.nombre_sala, f.nombre_ambito].join(" "));
        return palabras.every((p) => texto.includes(p));
      })
      .map((f) => f.id);
  }

  function aplicar() {
    const consulta = busqueda.value.trim();
    const ids = consulta
      ? (indice ? indice.search(consulta).map((r) => r.id) : buscarSinIndice(consulta))
      : ordenOriginal.map((li) => li.dataset.id);
    const visibles = ids
      .map((id) => elementos.get(id))
      .filter((li) => li && (!sala.value || li.dataset.sala === sala.value)
        && (!ambito.value || li.dataset.ambito === ambito.value));
    const conjunto = new Set(visibles);
    for (const li of ordenOriginal) li.hidden = !conjunto.has(li);
    lista.replaceChildren(...visibles, ...ordenOriginal.filter((li) => !conjunto.has(li)));
    const n = visibles.length;
    cuenta.textContent = `${n} ${n === 1 ? "tema" : "temas"}`;
    vacio.hidden = n > 0;
    const nuevos = new URLSearchParams();
    if (consulta) nuevos.set("q", consulta);
    if (sala.value) nuevos.set("sala", sala.value);
    if (ambito.value) nuevos.set("ambito", ambito.value);
    const texto = nuevos.toString();
    try { history.replaceState(null, "", texto ? `?${texto}#archivo` : location.pathname); } catch (error) { /* file:// */ }
  }

  document.getElementById("filtros").addEventListener("submit", (evento) => evento.preventDefault());
  busqueda.addEventListener("input", aplicar);
  sala.addEventListener("change", aplicar);
  ambito.addEventListener("change", aplicar);

  // Los filtros viajan en la dirección (?q=…&sala=…&ambito=…) para poder compartirlos.
  const params = new URLSearchParams(location.search);
  if (params.has("q")) busqueda.value = params.get("q");
  if (params.has("sala")) sala.value = params.get("sala");
  if (params.has("ambito")) ambito.value = params.get("ambito");
  if (busqueda.value || sala.value || ambito.value) aplicar();
})();
