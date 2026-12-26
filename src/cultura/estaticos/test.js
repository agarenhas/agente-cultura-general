// Test semanal: una pregunta por pantalla, resultado por salas y envío opcional (sección 15).
(function () {
  "use strict";

  const datos = JSON.parse(document.getElementById("datos-test").textContent);
  const preguntas = datos.preguntas;
  const params = new URLSearchParams(location.search);
  const codigo = params.get("c") || "";
  const conEnvio = Boolean(codigo && datos.url_envio);
  const ESPERA_MAXIMA_MS = 20000;

  // --- Almacenamiento: si localStorage no está disponible, se guarda en memoria. ---
  const memoria = {};
  const almacen = {
    leer(clave, porDefecto) {
      try {
        const texto = window.localStorage.getItem(clave);
        return texto === null ? porDefecto : JSON.parse(texto);
      } catch (error) {
        return clave in memoria ? memoria[clave] : porDefecto;
      }
    },
    guardar(clave, valor) {
      memoria[clave] = valor;
      try { window.localStorage.setItem(clave, JSON.stringify(valor)); } catch (error) { /* en memoria */ }
    },
    borrar(clave) {
      delete memoria[clave];
      try { window.localStorage.removeItem(clave); } catch (error) { /* nada */ }
    },
  };
  const CLAVE_PROGRESO = "cultura:progreso:" + datos.id;
  const CLAVE_HISTORIAL = "cultura:historial";
  const CLAVE_ALIAS = "cultura:alias";
  const CLAVE_PENDIENTES = "cultura:pendientes";

  const $ = (id) => document.getElementById(id);

  function nuevoId() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }

  // Las mismas reglas que limpiarAlias_ en google/Codigo.gs.
  function limpiarAlias(texto) {
    const alias = String(texto || "")
      .normalize("NFC")
      .replace(/[^\p{L}\p{N} ._-]/gu, "")
      .replace(/\s+/g, " ")
      .replace(/^[^\p{L}\p{N}]+/u, "")
      .slice(0, 30)
      .trim();
    return /\p{L}/u.test(alias) ? alias : "";
  }

  function leerReto() {
    const valor = params.get("reto") || "";
    const partes = valor.match(/^(.{1,20})-(\d{1,3})$/u);
    if (!partes) return null;
    const nombre = limpiarAlias(partes[1]);
    const marca = Number(partes[2]);
    if (!nombre || marca > preguntas.length) return null;
    return { nombre, marca };
  }
  const reto = leerReto();

  function formatoNota(aciertos, total) {
    return (Math.round((aciertos / total) * 100) / 10).toLocaleString("es-ES", {
      minimumFractionDigits: 1, maximumFractionDigits: 1,
    });
  }

  // --- Envío ---

  async function enviarResultado(urlEnvio, datosEnvio) {
    // Sin cabeceras: el texto plano evita la consulta CORS previa, que Google no contesta.
    const cuerpo = JSON.stringify(datosEnvio);
    try {
      const respuesta = await fetch(urlEnvio, { method: "POST", body: cuerpo });
      return await respuesta.json();
    } catch {
      // Algún navegador móvil no deja leer la respuesta. Se repite a ciegas: el
      // script reconoce el id y no guarda dos veces el mismo intento.
      await fetch(urlEnvio, { method: "POST", body: cuerpo, mode: "no-cors" });
      return { ok: true, sinConfirmar: true };
    }
  }

  function conLimite(promesa, ms) {
    return Promise.race([
      promesa,
      new Promise((_, rechazar) => setTimeout(() => rechazar(new Error("sin respuesta")), ms)),
    ]);
  }

  function pendientes() {
    const lista = almacen.leer(CLAVE_PENDIENTES, []);
    return Array.isArray(lista) ? lista : [];
  }

  function guardarPendiente(url, envio) {
    const lista = pendientes().filter((p) => p.envio.id !== envio.id);
    lista.push({ url, envio });
    almacen.guardar(CLAVE_PENDIENTES, lista.slice(-10));
  }

  function quitarPendiente(id) {
    almacen.guardar(CLAVE_PENDIENTES, pendientes().filter((p) => p.envio.id !== id));
  }

  // Devuelve {estado: "recibido" | "sin-confirmar" | "rechazado" | "fallido", ...}.
  async function intentarEnvio(url, envio) {
    guardarPendiente(url, envio);
    let respuesta;
    try {
      respuesta = await conLimite(enviarResultado(url, envio), ESPERA_MAXIMA_MS);
    } catch (error) {
      return { estado: "fallido" };
    }
    if (respuesta && respuesta.ok) {
      quitarPendiente(envio.id);
      return respuesta.sinConfirmar
        ? { estado: "sin-confirmar" }
        : { estado: "recibido", aciertos: respuesta.aciertos, total: respuesta.total };
    }
    // El script ha contestado que no: se enseña el motivo y no se repite solo.
    quitarPendiente(envio.id);
    const motivo = respuesta && typeof respuesta.motivo === "string"
      ? respuesta.motivo : "No se ha podido guardar el resultado.";
    return { estado: "rechazado", motivo };
  }

  // En cada visita se reintentan los envíos que se quedaron sin llegar.
  async function reintentarPendientes() {
    for (const pendiente of pendientes()) {
      if (pendiente.envio.id === (estado && estado.intento)) continue;
      await intentarEnvio(pendiente.url, pendiente.envio);
    }
  }

  // --- Estado del intento ---

  let estado = null;  // {intento, enviar, alias, indice, respuestas, terminado}
  let cronometro = { acumulado: 0, desde: null };
  let respondida = false;

  function guardarProgreso() { almacen.guardar(CLAVE_PROGRESO, estado); }

  function iniciarCronometro() {
    cronometro = { acumulado: 0, desde: document.visibilityState === "visible" ? performance.now() : null };
  }
  function pararCronometro() {
    if (cronometro.desde !== null) {
      cronometro.acumulado += performance.now() - cronometro.desde;
      cronometro.desde = null;
    }
    return Math.round(cronometro.acumulado / 1000);
  }
  document.addEventListener("visibilitychange", () => {
    if (respondida || !estado || estado.terminado) return;
    if (document.visibilityState === "visible") {
      if (cronometro.desde === null) cronometro.desde = performance.now();
    } else if (cronometro.desde !== null) {
      cronometro.acumulado += performance.now() - cronometro.desde;
      cronometro.desde = null;
    }
  });

  function mostrar(id) {
    for (const pantalla of document.querySelectorAll(".pantalla")) pantalla.hidden = pantalla.id !== id;
  }

  function empezar(enviar, alias) {
    estado = { intento: nuevoId(), enviar, alias, indice: 0, respuestas: [], terminado: false };
    guardarProgreso();
    mostrarPregunta();
  }

  // --- Pantalla de entrada ---

  function prepararEntrada() {
    document.title = datos.titulo + " · Cultura general";
    if (reto) {
      $("reto").hidden = false;
      $("reto").textContent = `${reto.nombre} ha acertado ${reto.marca} de ${preguntas.length}. ¿Lo superas?`;
    }
    const guardado = almacen.leer(CLAVE_PROGRESO, null);
    if (guardado && !guardado.terminado && guardado.indice > 0 && guardado.indice < preguntas.length) {
      $("seguir").hidden = false;
      $("seguir-texto").textContent = `Lo dejaste en la pregunta ${guardado.indice + 1} de ${preguntas.length}.`;
      estado = guardado;
    }
    if (conEnvio) {
      $("con-envio").hidden = false;
      $("alias").value = almacen.leer(CLAVE_ALIAS, "") || "";
    } else {
      $("sin-envio").hidden = false;
    }
    mostrar("entrada");
  }

  $("con-envio").addEventListener("submit", (evento) => {
    evento.preventDefault();
    const alias = limpiarAlias($("alias").value);
    if (!alias) {
      $("error-alias").textContent = "Escribe un alias con alguna letra.";
      $("alias").setAttribute("aria-invalid", "true");
      $("alias").focus();
      return;
    }
    almacen.guardar(CLAVE_ALIAS, alias);
    empezar(true, alias);
  });

  // --- Preguntas ---

  function mostrarPregunta() {
    const pregunta = preguntas[estado.indice];
    respondida = false;
    mostrar("pregunta");
    document.body.style.setProperty("--sala", pregunta.color);
    $("progreso").textContent = `Pregunta ${estado.indice + 1} de ${preguntas.length}`;
    $("sala-pregunta").textContent = `Sala de ${pregunta.sala} · ${pregunta.tema}`;
    $("enunciado").textContent = pregunta.enunciado;
    const contenedor = $("opciones");
    contenedor.replaceChildren();
    pregunta.opciones.forEach((texto, indice) => {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "opcion";
      boton.dataset.indice = String(indice);
      const numero = document.createElement("span");
      numero.className = "opcion-numero";
      numero.setAttribute("aria-hidden", "true");
      numero.textContent = String(indice + 1);
      const etiqueta = document.createElement("span");
      etiqueta.className = "opcion-texto";
      etiqueta.textContent = texto;
      const marca = document.createElement("span");
      marca.className = "opcion-marca";
      boton.append(numero, etiqueta, marca);
      boton.addEventListener("click", () => responder(indice));
      contenedor.append(boton);
    });
    document.querySelector("[data-accion='en-blanco']").hidden = false;
    $("respuesta").hidden = true;
    $("enunciado").focus();
    iniciarCronometro();
  }

  function responder(elegida) {
    if (respondida) return;
    respondida = true;
    const pregunta = preguntas[estado.indice];
    const segundos = pararCronometro();
    const acierto = elegida === pregunta.correcta;
    estado.respuestas[estado.indice] = {
      p: pregunta.id,
      r: elegida === null ? null : pregunta.orden[elegida],
      t: segundos,
      elegida,
      acierto,
    };
    estado.indice += 1;
    estado.terminado = estado.indice >= preguntas.length;
    guardarProgreso();

    for (const boton of $("opciones").querySelectorAll(".opcion")) {
      const indice = Number(boton.dataset.indice);
      boton.disabled = true;
      const marca = boton.querySelector(".opcion-marca");
      if (indice === pregunta.correcta) {
        boton.classList.add("es-correcta");
        marca.textContent = indice === elegida ? "✓ Tu respuesta, correcta" : "✓ Respuesta correcta";
      } else if (indice === elegida) {
        boton.classList.add("es-incorrecta");
        marca.textContent = "✗ Tu respuesta";
      }
    }
    document.querySelector("[data-accion='en-blanco']").hidden = true;
    const veredicto = $("veredicto");
    veredicto.className = "veredicto " + (acierto ? "bien" : "mal");
    veredicto.textContent = acierto ? "✓ Correcta" : elegida === null ? "– En blanco" : "✗ No es correcta";
    $("explicacion").textContent = pregunta.explicacion;
    $("enlace-diapositiva").href = pregunta.enlace;
    $("siguiente").textContent = estado.terminado ? "Ver el resultado" : "Siguiente";
    $("respuesta").hidden = false;
    $("siguiente").focus();
  }

  function siguiente() {
    if (!respondida) return;
    if (estado.terminado) mostrarResultado(true);
    else mostrarPregunta();
  }

  document.addEventListener("keydown", (evento) => {
    if ($("pregunta").hidden || evento.altKey || evento.ctrlKey || evento.metaKey) return;
    if (evento.target instanceof HTMLInputElement || evento.target instanceof HTMLTextAreaElement) return;
    const numero = Number(evento.key);
    if (!respondida && Number.isInteger(numero) && numero >= 1 && numero <= preguntas[estado.indice].opciones.length) {
      evento.preventDefault();
      responder(numero - 1);
    } else if (respondida && evento.key === "Enter" && evento.target === document.body) {
      evento.preventDefault();
      siguiente();
    }
  });

  // --- Resultado ---

  function contarAciertos() {
    return estado.respuestas.filter((r) => r && r.acierto).length;
  }

  function mostrarResultado(recienTerminado) {
    const total = preguntas.length;
    const aciertos = contarAciertos();
    document.body.style.removeProperty("--sala");
    $("progreso").textContent = "";
    mostrar("resultado");
    $("titulo-resultado").textContent = `Has acertado ${aciertos} de ${total}`;
    $("nota").textContent = `Nota: ${formatoNota(aciertos, total)} sobre 10`;
    if (reto) {
      const frase = aciertos > reto.marca ? "Has superado" : aciertos === reto.marca ? "Has igualado" : "No has llegado a";
      $("reto-resultado").hidden = false;
      $("reto-resultado").textContent = `${frase} la marca de ${reto.nombre} (${reto.marca}).`;
    }

    const salas = new Map();
    preguntas.forEach((pregunta, indice) => {
      const fila = salas.get(pregunta.sala) || { color: pregunta.color, aciertos: 0, total: 0 };
      fila.total += 1;
      if (estado.respuestas[indice] && estado.respuestas[indice].acierto) fila.aciertos += 1;
      salas.set(pregunta.sala, fila);
    });
    const lista = $("por-salas");
    lista.replaceChildren();
    for (const [sala, fila] of salas) {
      const elemento = document.createElement("li");
      elemento.style.setProperty("--sala", fila.color);
      const nombre = document.createElement("span");
      nombre.className = "sala-nombre";
      nombre.textContent = sala;
      const barra = document.createElement("span");
      barra.className = "sala-barra";
      barra.setAttribute("aria-hidden", "true");
      const relleno = document.createElement("span");
      relleno.style.width = `${(100 * fila.aciertos) / fila.total}%`;
      barra.append(relleno);
      const cuenta = document.createElement("span");
      cuenta.className = "sala-cuenta";
      cuenta.textContent = `${fila.aciertos} de ${fila.total}`;
      elemento.append(nombre, barra, cuenta);
      lista.append(elemento);
    }

    const fallos = $("fallos");
    fallos.replaceChildren();
    preguntas.forEach((pregunta, indice) => {
      const respuesta = estado.respuestas[indice];
      if (respuesta && respuesta.acierto) return;
      const elemento = document.createElement("li");
      const enunciado = document.createElement("p");
      enunciado.className = "fallo-enunciado";
      enunciado.textContent = pregunta.enunciado;
      const tuya = document.createElement("p");
      tuya.className = "fallo-tuya";
      tuya.textContent = respuesta && respuesta.elegida !== null
        ? `✗ Respondiste: ${pregunta.opciones[respuesta.elegida]}` : "– La dejaste en blanco";
      const buena = document.createElement("p");
      buena.className = "fallo-buena";
      buena.textContent = `✓ Correcta: ${pregunta.opciones[pregunta.correcta]}`;
      const explicacion = document.createElement("p");
      explicacion.textContent = pregunta.explicacion;
      const enlace = document.createElement("a");
      enlace.href = pregunta.enlace;
      enlace.target = "_blank";
      enlace.rel = "noopener";
      enlace.textContent = "Ver la diapositiva";
      elemento.append(enunciado, tuya, buena, explicacion, enlace);
      fallos.append(elemento);
    });
    $("titulo-fallos").hidden = fallos.children.length === 0;
    if (fallos.children.length === 0) {
      const elemento = document.createElement("li");
      elemento.textContent = "Ninguna: lo has acertado todo.";
      fallos.append(elemento);
      $("titulo-fallos").hidden = false;
    }

    if (recienTerminado) {
      const historial = almacen.leer(CLAVE_HISTORIAL, []);
      const lista = Array.isArray(historial) ? historial : [];
      if (!lista.some((h) => h.intento === estado.intento)) {
        lista.push({ intento: estado.intento, test: datos.id, titulo: datos.titulo, aciertos, total,
                     cuando: new Date().toISOString() });
        almacen.guardar(CLAVE_HISTORIAL, lista.slice(-20));
      }
    }
    pintarHistorial();
    $("nombre-reto").value = estado.alias || almacen.leer(CLAVE_ALIAS, "") || "";
    $("titulo-resultado").focus();
    if (estado.enviar && recienTerminado) enviarIntento();
  }

  function pintarHistorial() {
    const historial = almacen.leer(CLAVE_HISTORIAL, []);
    const lista = $("historial");
    lista.replaceChildren();
    const ultimos = (Array.isArray(historial) ? historial : []).slice(-5).reverse();
    for (const h of ultimos) {
      const elemento = document.createElement("li");
      const fecha = new Date(h.cuando).toLocaleDateString("es-ES", { day: "numeric", month: "long" });
      elemento.textContent = `${h.titulo}: ${h.aciertos} de ${h.total} (${fecha})`;
      lista.append(elemento);
    }
  }

  async function enviarIntento() {
    const envio = {
      codigo,
      id: estado.intento,
      test: datos.id,
      alias: estado.alias,
      respuestas: estado.respuestas.map((r) => ({ p: r.p, r: r.r, t: r.t })),
    };
    $("envio").hidden = false;
    $("reintentar").hidden = true;
    $("envio-estado").textContent = "Enviando el resultado…";
    const resultado = await intentarEnvio(datos.url_envio, envio);
    const textos = {
      recibido: "✓ El resultado ha llegado.",
      "sin-confirmar": "Enviado, pero el navegador no deja confirmar que haya llegado.",
      fallido: "✗ No ha llegado. Se queda guardado y se intentará otra vez en tu próxima visita.",
    };
    $("envio-estado").textContent = resultado.estado === "rechazado"
      ? `✗ No se ha guardado: ${resultado.motivo}` : textos[resultado.estado];
    $("envio").dataset.estado = resultado.estado;
    $("reintentar").hidden = resultado.estado === "recibido" || resultado.estado === "sin-confirmar";
  }

  // --- Compartir ---

  function textoReto() {
    const nombre = limpiarAlias($("nombre-reto").value).slice(0, 20) || "Alguien";
    const enlace = new URL(location.pathname, location.href);
    enlace.searchParams.set("reto", `${nombre}-${contarAciertos()}`);
    if (codigo) enlace.searchParams.set("c", codigo);
    return `He acertado ${contarAciertos()} de ${preguntas.length} en el ${datos.titulo} de Cultura general. ¿Lo superas? ${enlace.href}`;
  }

  async function copiarReto() {
    const texto = textoReto();
    const area = $("texto-reto");
    area.value = texto;
    try {
      await navigator.clipboard.writeText(texto);
      $("aviso-copiado").textContent = "Texto copiado.";
      area.hidden = true;
    } catch (error) {
      area.hidden = false;
      area.select();
      $("aviso-copiado").textContent = "Cópialo desde aquí.";
    }
  }

  // --- Botones ---

  document.addEventListener("click", (evento) => {
    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const accion = boton.dataset.accion;
    if (accion === "empezar-sin-enviar") empezar(false, "");
    else if (accion === "seguir") mostrarPregunta();
    else if (accion === "empezar-de-nuevo") {
      $("seguir").hidden = true;
      almacen.borrar(CLAVE_PROGRESO);
      estado = null;
      (conEnvio ? $("alias") : document.querySelector("#sin-envio button")).focus();
    } else if (accion === "en-blanco") responder(null);
    else if (accion === "siguiente") siguiente();
    else if (accion === "repetir") {
      almacen.borrar(CLAVE_PROGRESO);
      estado = null;
      $("envio").hidden = true;
      $("compartir").hidden = true;
      $("seguir").hidden = true;
      prepararEntrada();
      document.querySelector(conEnvio ? "#alias" : "#sin-envio button").focus();
    } else if (accion === "compartir") {
      $("compartir").hidden = false;
      $("nombre-reto").focus();
    } else if (accion === "copiar-reto") copiarReto();
    else if (accion === "reintentar") enviarIntento();
  });

  // --- Arranque ---

  const guardado = almacen.leer(CLAVE_PROGRESO, null);
  if (guardado && guardado.terminado && Array.isArray(guardado.respuestas)
      && guardado.respuestas.length === preguntas.length) {
    estado = guardado;
    mostrarResultado(false);
    const pendiente = pendientes().find((p) => p.envio.id === estado.intento);
    if (estado.enviar && pendiente) enviarIntento();
  } else {
    prepararEntrada();
  }
  reintentarPendientes();
})();
