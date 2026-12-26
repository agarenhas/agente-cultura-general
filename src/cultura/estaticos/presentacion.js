// Presentación: reveal.js en pantallas anchas y modo lectura en un móvil en vertical.
(function () {
  "use strict";

  const cuerpo = document.body;
  const contenedor = document.getElementById("presentacion");
  const params = new URLSearchParams(location.search);
  const imprimir = params.get("view") === "print" || params.has("print-pdf");
  const movilVertical = window.matchMedia("(max-width: 760px) and (orientation: portrait)");
  const sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const lectura = movilVertical.matches && !imprimir;

  function numeroDesdeHash() {
    const coincidencia = location.hash.match(/^#\/?d?(\d+)/);
    return coincidencia ? Number(coincidencia[1]) : 1;
  }

  function avisar(texto) {
    const aviso = document.querySelector(".aviso-copiado");
    if (!aviso) return;
    aviso.textContent = texto;
    setTimeout(() => { aviso.textContent = ""; }, 2500);
  }

  let reveal = null;
  if (lectura) {
    cuerpo.classList.add("lectura");
    contenedor.classList.remove("reveal");
    const destino = document.getElementById("d" + numeroDesdeHash());
    if (destino && location.hash) destino.scrollIntoView();
  } else {
    // El modo de reveal se decide al cargar; si cambia la orientación, se recarga en la misma diapositiva.
    reveal = new Reveal(contenedor, {
      width: 1600,
      height: 900,
      margin: 0.02,
      embedded: !imprimir,
      hash: true,
      hashOneBasedIndex: true,  // #/3 es la tercera diapositiva, como #d3 en modo lectura
      controls: true,
      controlsTutorial: false,
      progress: true,
      slideNumber: false,
      transition: sinMovimiento ? "none" : "fade",
      backgroundTransition: "none",
      scrollActivationWidth: null,
      keyboard: true,
      touch: true,
      overview: true,
      view: imprimir ? "print" : null,
      pdfSeparateFragments: false,
    });
    reveal.initialize().then(() => {
      reveal.getSlidesElement().setAttribute("tabindex", "-1");
      mostrarExplicacion();
    });
    reveal.on("slidechanged", mostrarExplicacion);
  }

  // Panel bajo la diapositiva con su explicación (las notas). Abierto salvo que se haya cerrado.
  const panel = document.getElementById("explicacion");
  const botonExplicacion = document.querySelector('[data-accion="explicacion"]');
  const CLAVE_EXPLICACION = "cultura:explicacion";

  function explicacionAbierta() {
    try {
      return localStorage.getItem(CLAVE_EXPLICACION) !== "cerrada";
    } catch {
      return true;
    }
  }

  function mostrarExplicacion() {
    if (!reveal || !panel) return;
    const notas = reveal.getCurrentSlide()?.querySelector("aside.notes p:last-child");
    const abierta = explicacionAbierta();
    if (botonExplicacion) botonExplicacion.setAttribute("aria-pressed", String(abierta));
    panel.textContent = notas ? notas.textContent : "";
    panel.hidden = imprimir || !abierta || !notas;
    reveal.layout();
  }

  movilVertical.addEventListener("change", () => {
    if (imprimir) return;
    const actual = reveal ? reveal.getIndices().h + 1 : numeroVisible();
    location.replace(location.pathname + location.search + "#d" + actual);
    location.reload();
  });

  function numeroVisible() {
    const secciones = [...document.querySelectorAll("section.d")];
    const visible = secciones.find((s) => s.getBoundingClientRect().bottom > 120);
    return visible ? secciones.indexOf(visible) + 1 : 1;
  }

  function irA(indice) {
    if (reveal) reveal.slide(indice);
    else document.getElementById("d" + (indice + 1))?.scrollIntoView();
  }

  const dialogos = {
    indice: document.getElementById("indice"),
    correcciones: document.getElementById("correcciones"),
  };

  document.querySelectorAll("[data-ir]").forEach((enlace) => {
    enlace.addEventListener("click", (evento) => {
      evento.preventDefault();
      dialogos.indice.close();
      irA(Number(enlace.dataset.ir));
    });
  });

  document.querySelector(".barra-acciones").addEventListener("click", async (evento) => {
    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const accion = boton.dataset.accion;
    if (accion === "imprimir") return; // el enlace abre ?view=print
    evento.preventDefault();
    if (accion === "explicacion") {
      try {
        localStorage.setItem(CLAVE_EXPLICACION, explicacionAbierta() ? "cerrada" : "abierta");
      } catch {
        // sin almacenamiento, el botón no recuerda la elección
      }
      mostrarExplicacion();
    } else if (accion === "indice" || accion === "correcciones") {
      dialogos[accion].showModal();
    } else if (accion === "pantalla") {
      const objetivo = document.documentElement;
      if (document.fullscreenElement) document.exitFullscreen();
      else if (objetivo.requestFullscreen) objetivo.requestFullscreen();
    } else if (accion === "copiar") {
      const enlace = location.origin + location.pathname;
      try {
        await navigator.clipboard.writeText(enlace);
        avisar("Enlace copiado");
      } catch {
        window.prompt("Copia el enlace:", enlace);
      }
    }
  });
})();
