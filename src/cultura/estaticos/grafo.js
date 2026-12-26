// Grafo de lo aprendido: moverse, acercarse, buscar y ver de dónde sale cada relación.
// La posición de cada nodo viene calculada en el HTML; aquí solo se navega.
(function () {
  "use strict";

  const svg = document.getElementById("lienzo-grafo");
  const datosHtml = document.getElementById("datos-grafo");
  if (!svg || !datosHtml) return;

  const datos = JSON.parse(datosHtml.textContent);
  const ficha = document.getElementById("ficha");
  const buscador = document.getElementById("buscar");
  const sugerencias = document.getElementById("sugerencias");
  const filtroSala = document.getElementById("sala");
  const raiz = "../";

  const elementos = new Map();
  svg.querySelectorAll(".nodo").forEach((g) => elementos.set(g.dataset.id, g));
  const lineas = [...svg.querySelectorAll(".arista")];

  // Vecinos y relaciones de cada nodo, en las dos direcciones.
  const relaciones = new Map();
  datos.aristas.forEach((arista, i) => {
    for (const [propio, otro, sentido] of [[arista.o, arista.d, "sale"], [arista.d, arista.o, "entra"]]) {
      if (!relaciones.has(propio)) relaciones.set(propio, []);
      relaciones.get(propio).push({ arista, otro, sentido, linea: lineas[i] });
    }
  });

  // ---------- Vista: viewBox que se mueve y se escala ----------
  const inicial = svg.viewBox.baseVal;
  const vista = { x: inicial.x, y: inicial.y, w: inicial.width, h: inicial.height };
  const total = { ...vista };

  function aplicarVista() {
    svg.setAttribute("viewBox", `${vista.x} ${vista.y} ${vista.w} ${vista.h}`);
    svg.classList.toggle("cerca", svg.dataset.pocas === "si" || vista.w < total.w * 0.55);
  }

  function escalar(factor, cx = vista.x + vista.w / 2, cy = vista.y + vista.h / 2) {
    const nuevoAncho = Math.min(Math.max(vista.w * factor, total.w * 0.08), total.w * 2);
    const real = nuevoAncho / vista.w;
    vista.x = cx - (cx - vista.x) * real;
    vista.y = cy - (cy - vista.y) * real;
    vista.w *= real;
    vista.h *= real;
    aplicarVista();
  }

  function puntoSvg(evento) {
    const caja = svg.getBoundingClientRect();
    return {
      x: vista.x + ((evento.clientX - caja.left) / caja.width) * vista.w,
      y: vista.y + ((evento.clientY - caja.top) / caja.height) * vista.h,
    };
  }

  svg.addEventListener("wheel", (evento) => {
    evento.preventDefault();
    const p = puntoSvg(evento);
    escalar(evento.deltaY > 0 ? 1.15 : 1 / 1.15, p.x, p.y);
  }, { passive: false });

  // Arrastrar con el ratón o un dedo; pellizcar con dos.
  const punteros = new Map();
  let arrastre = null;
  let movido = false;
  svg.addEventListener("pointerdown", (evento) => {
    punteros.set(evento.pointerId, { x: evento.clientX, y: evento.clientY });
    arrastre = { x: evento.clientX, y: evento.clientY, vx: vista.x, vy: vista.y };
    movido = false;
  });
  svg.addEventListener("pointermove", (evento) => {
    if (!punteros.has(evento.pointerId)) return;
    const caja = svg.getBoundingClientRect();
    if (punteros.size === 2) {
      const [a, b] = [...punteros.values()];
      const antes = Math.hypot(a.x - b.x, a.y - b.y);
      punteros.set(evento.pointerId, { x: evento.clientX, y: evento.clientY });
      const [c, d] = [...punteros.values()];
      const despues = Math.hypot(c.x - d.x, c.y - d.y);
      if (antes > 0 && despues > 0) escalar(antes / despues);
      movido = true;
      return;
    }
    punteros.set(evento.pointerId, { x: evento.clientX, y: evento.clientY });
    const dx = evento.clientX - arrastre.x;
    const dy = evento.clientY - arrastre.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) movido = true;
    if (!movido) return;
    svg.setPointerCapture(evento.pointerId);
    vista.x = arrastre.vx - (dx / caja.width) * vista.w;
    vista.y = arrastre.vy - (dy / caja.height) * vista.h;
    aplicarVista();
  });
  function soltar(evento) {
    punteros.delete(evento.pointerId);
    if (punteros.size === 1) {
      const [resto] = [...punteros.values()];
      arrastre = { x: resto.x, y: resto.y, vx: vista.x, vy: vista.y };
    }
  }
  svg.addEventListener("pointerup", soltar);
  svg.addEventListener("pointercancel", soltar);

  document.querySelectorAll("[data-zoom]").forEach((boton) => {
    boton.addEventListener("click", () => {
      if (boton.dataset.zoom === "acercar") escalar(1 / 1.4);
      else if (boton.dataset.zoom === "alejar") escalar(1.4);
      else {
        Object.assign(vista, total);
        aplicarVista();
      }
    });
  });

  function centrarEn(id) {
    const g = elementos.get(id);
    if (!g) return;
    const { e: x, f: y } = g.transform.baseVal.consolidate().matrix;
    const ancho = Math.min(vista.w, total.w * 0.45);
    const alto = ancho * (total.h / total.w);
    Object.assign(vista, { x: x - ancho / 2, y: y - alto / 2, w: ancho, h: alto });
    aplicarVista();
  }

  // ---------- Selección y ficha ----------
  function crear(etiqueta, clase, texto) {
    const elemento = document.createElement(etiqueta);
    if (clase) elemento.className = clase;
    if (texto !== undefined) elemento.textContent = texto;
    return elemento;
  }

  function enlaceTema(temaId, diapositiva) {
    const tema = datos.temas[temaId];
    const enlace = crear("a", "", `Pieza ${tema.pieza}, ${tema.titulo}`);
    enlace.href = `${raiz}temas/${temaId}/${diapositiva ? "#/" + diapositiva : ""}`;
    return enlace;
  }

  function elegir(id, { centrar = false } = {}) {
    const nodo = datos.nodos[id];
    if (!nodo) return;
    svg.classList.add("con-seleccion");
    svg.querySelectorAll(".activo, .vecino, .activa").forEach((e) => e.classList.remove("activo", "vecino", "activa"));
    elementos.get(id)?.classList.add("activo");
    const propias = relaciones.get(id) || [];
    propias.forEach(({ otro, linea }) => {
      elementos.get(otro)?.classList.add("vecino");
      linea?.classList.add("activa");
    });

    ficha.replaceChildren();
    ficha.append(crear("p", "ficha-tipo", nodo.tipo), crear("h2", "", nodo.nombre));
    const temas = crear("p", "ficha-temas");
    temas.append(nodo.temas.length > 1 ? "Aparece en: " : "Aparece en ");
    nodo.temas.forEach((temaId, i) => {
      if (i) temas.append("; ");
      temas.append(enlaceTema(temaId));
    });
    ficha.append(temas);
    if (nodo.qid) {
      const wikidata = crear("a", "ficha-wikidata", `Wikidata ${nodo.qid}`);
      wikidata.href = `https://www.wikidata.org/wiki/${nodo.qid}`;
      wikidata.rel = "noopener";
      ficha.append(wikidata);
    }
    if (propias.length) {
      ficha.append(crear("h3", "", propias.length === 1 ? "1 relación" : `${propias.length} relaciones`));
      const lista = crear("ul", "ficha-relaciones");
      propias.forEach(({ arista, otro, sentido }) => {
        const item = crear("li");
        const cabeza = crear("p", "relacion");
        const vecino = crear("button", "enlace", datos.nodos[otro].nombre);
        vecino.type = "button";
        vecino.addEventListener("click", () => elegir(otro, { centrar: true }));
        if (sentido === "sale") cabeza.append(`${arista.tipo} `, vecino);
        else cabeza.append(vecino, ` ${arista.tipo} ${nodo.nombre}`);
        const frase = crear("p", "frase", arista.frase);
        const fuente = crear("p", "de-donde");
        fuente.append("En ", enlaceTema(arista.tema, arista.diapositiva));
        item.append(cabeza, frase, fuente);
        lista.append(item);
      });
      ficha.append(lista);
    }
    if (centrar) centrarEn(id);
    history.replaceState(null, "", "#" + encodeURIComponent(id));
  }

  function soltarSeleccion() {
    svg.classList.remove("con-seleccion");
    svg.querySelectorAll(".activo, .vecino, .activa").forEach((e) => e.classList.remove("activo", "vecino", "activa"));
  }

  svg.addEventListener("click", (evento) => {
    if (movido) return;
    const g = evento.target.closest(".nodo");
    if (g) elegir(g.dataset.id);
    else soltarSeleccion();
  });
  svg.addEventListener("keydown", (evento) => {
    const g = evento.target.closest(".nodo");
    if (g && (evento.key === "Enter" || evento.key === " ")) {
      evento.preventDefault();
      elegir(g.dataset.id);
    }
  });
  document.querySelectorAll("[data-elegir]").forEach((boton) => {
    boton.addEventListener("click", () => {
      elegir(boton.dataset.elegir, { centrar: true });
      svg.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });

  // ---------- Búsqueda sin tildes ni mayúsculas ----------
  const normalizar = (texto) => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const indice = Object.entries(datos.nodos).map(([id, nodo]) => ({ id, nombre: nodo.nombre, clave: normalizar(nodo.nombre) }));

  function buscar() {
    const consulta = normalizar(buscador.value);
    sugerencias.replaceChildren();
    if (!consulta) {
      sugerencias.hidden = true;
      return [];
    }
    const encontrados = indice
      .filter((e) => e.clave.includes(consulta))
      .sort((a, b) => a.clave.indexOf(consulta) - b.clave.indexOf(consulta) || a.clave.localeCompare(b.clave))
      .slice(0, 8);
    encontrados.forEach((e) => {
      const item = crear("li");
      const boton = crear("button", "enlace", e.nombre);
      boton.type = "button";
      boton.setAttribute("role", "option");
      boton.addEventListener("click", () => {
        elegir(e.id, { centrar: true });
        sugerencias.hidden = true;
      });
      item.append(boton);
      sugerencias.append(item);
    });
    if (!encontrados.length) sugerencias.append(crear("li", "sin-resultados", "No hay ninguna entidad con ese nombre."));
    sugerencias.hidden = false;
    return encontrados;
  }
  buscador?.addEventListener("input", buscar);
  buscador?.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      const [primero] = buscar();
      if (primero) {
        elegir(primero.id, { centrar: true });
        sugerencias.hidden = true;
      }
    } else if (evento.key === "Escape") {
      sugerencias.hidden = true;
    }
  });

  // ---------- Filtro por sala ----------
  filtroSala?.addEventListener("change", () => {
    const sala = filtroSala.value;
    const dentro = (temas) => !sala || temas.some((t) => datos.temas[t].sala === sala);
    elementos.forEach((g, id) => g.classList.toggle("fuera", !dentro(datos.nodos[id].temas)));
    datos.aristas.forEach((arista, i) => {
      const visible = dentro(datos.nodos[arista.o].temas) && dentro(datos.nodos[arista.d].temas);
      lineas[i].classList.toggle("fuera", !visible);
    });
    svg.querySelectorAll(".halo").forEach((halo) => {
      halo.classList.toggle("fuera", Boolean(sala) && datos.temas[halo.dataset.tema].sala !== sala);
    });
  });

  aplicarVista();
  const desdeEnlace = decodeURIComponent(location.hash.slice(1));
  if (desdeEnlace && datos.nodos[desdeEnlace]) elegir(desdeEnlace, { centrar: true });
})();
