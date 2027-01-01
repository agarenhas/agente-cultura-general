// Grafo de lo aprendido, en 3D. Las posiciones vienen calculadas en el HTML; aquí se dibuja,
// se navega con la cámara y se colocan los nombres en pantalla sin que se pisen.
import * as THREE from "three";
import { OrbitControls } from "./three/OrbitControls.js";

const contenedor = document.getElementById("escena");
const datosHtml = document.getElementById("datos-grafo");

if (contenedor && datosHtml) iniciar();

function iniciar() {
  const datos = JSON.parse(datosHtml.textContent);
  const capaEtiquetas = document.getElementById("etiquetas");
  const ficha = document.getElementById("ficha");
  const buscador = document.getElementById("buscar");
  const sugerencias = document.getElementById("sugerencias");
  const filtroSala = document.getElementById("sala");
  const sinMovimiento = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const raiz = "../";

  const ids = Object.keys(datos.nodos);
  const indiceDe = new Map(ids.map((id, i) => [id, i]));
  const nodos = ids.map((id) => ({ id, ...datos.nodos[id] }));

  // Relaciones de cada nodo, en las dos direcciones.
  const relaciones = new Map(ids.map((id) => [id, []]));
  datos.aristas.forEach((arista) => {
    relaciones.get(arista.o)?.push({ arista, otro: arista.d, sentido: "sale" });
    relaciones.get(arista.d)?.push({ arista, otro: arista.o, sentido: "entra" });
  });

  // ---------- Escena ----------
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  } catch {
    document.getElementById("sin-3d").hidden = false;
    document.getElementById("ayuda-escena").hidden = true;
    prepararBusquedaYLista(null);
    return;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  contenedor.prepend(renderer.domElement);

  const escena = new THREE.Scene();
  escena.fog = new THREE.Fog(0xffffff, 1, 2);
  const camara = new THREE.PerspectiveCamera(45, 1, 1, 20000);
  escena.add(new THREE.AmbientLight(0xffffff, 1.6));
  const luz = new THREE.DirectionalLight(0xffffff, 1.6);
  luz.position.set(1, 2, 3);
  camara.add(luz);
  escena.add(camara);

  const controles = new OrbitControls(camara, renderer.domElement);
  controles.enableDamping = true;
  controles.dampingFactor = 0.08;
  controles.screenSpacePanning = true;
  controles.zoomToCursor = true;
  controles.autoRotateSpeed = 0.6;

  // Esferas de los temas: translúcidas, para ver qué entidades van juntas.
  const radioTema = datos.radio_tema;
  const geometriaTema = new THREE.SphereGeometry(radioTema, 48, 24);
  const halos = new Map();
  for (const [temaId, tema] of Object.entries(datos.temas)) {
    const halo = new THREE.Mesh(
      geometriaTema,
      new THREE.MeshBasicMaterial({ color: tema.color, transparent: true, opacity: 0.06, depthWrite: false })
    );
    halo.position.fromArray(tema.p);
    halo.renderOrder = -1;
    escena.add(halo);
    halos.set(temaId, halo);
  }

  // Nodos: una sola malla instanciada; los puentes, con un anillo oscuro detrás.
  const geometriaNodo = new THREE.SphereGeometry(1, 24, 16);
  const mallaNodos = new THREE.InstancedMesh(geometriaNodo, new THREE.MeshLambertMaterial(), nodos.length);
  const puentes = nodos.filter((n) => n.temas.length > 1);
  const mallaAnillos = new THREE.InstancedMesh(
    geometriaNodo,
    new THREE.MeshBasicMaterial({ color: 0x1a1d23, side: THREE.BackSide }),
    Math.max(puentes.length, 1)
  );
  mallaAnillos.count = puentes.length;
  const colorBase = nodos.map((n) => new THREE.Color(datos.temas[n.temas[0]].color));
  const blanco = new THREE.Color(0xffffff);
  const matriz = new THREE.Matrix4();
  const visible = nodos.map(() => true);

  function colocarInstancias() {
    const cero = new THREE.Matrix4().makeScale(0, 0, 0);
    nodos.forEach((n, i) => {
      if (!visible[i]) return mallaNodos.setMatrixAt(i, cero);
      matriz.makeScale(n.r, n.r, n.r).setPosition(n.p[0], n.p[1], n.p[2]);
      mallaNodos.setMatrixAt(i, matriz);
    });
    puentes.forEach((n, j) => {
      const r = n.r * 1.3;
      if (!visible[indiceDe.get(n.id)]) return mallaAnillos.setMatrixAt(j, cero);
      matriz.makeScale(r, r, r).setPosition(n.p[0], n.p[1], n.p[2]);
      mallaAnillos.setMatrixAt(j, matriz);
    });
    mallaNodos.instanceMatrix.needsUpdate = true;
    mallaAnillos.instanceMatrix.needsUpdate = true;
    mallaNodos.computeBoundingSphere();
  }
  escena.add(mallaAnillos, mallaNodos);

  // Aristas: las de fondo, grises; las de la entidad elegida, en otra capa oscura.
  const materialFondo = new THREE.LineBasicMaterial({ color: 0x8a919c, transparent: true, opacity: 0.45 });
  const lineasFondo = new THREE.LineSegments(new THREE.BufferGeometry(), materialFondo);
  const lineasActivas = new THREE.LineSegments(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({ color: 0x1a1d23 })
  );
  escena.add(lineasFondo, lineasActivas);

  function geometriaDe(aristas) {
    const puntos = new Float32Array(aristas.length * 6);
    aristas.forEach((a, k) => {
      puntos.set(datos.nodos[a.o].p, k * 6);
      puntos.set(datos.nodos[a.d].p, k * 6 + 3);
    });
    const geometria = new THREE.BufferGeometry();
    geometria.setAttribute("position", new THREE.BufferAttribute(puntos, 3));
    return geometria;
  }
  function dibujarFondo() {
    lineasFondo.geometry.dispose();
    lineasFondo.geometry = geometriaDe(
      datos.aristas.filter((a) => visible[indiceDe.get(a.o)] && visible[indiceDe.get(a.d)])
    );
  }

  // ---------- Selección ----------
  let elegido = null;
  let resaltados = new Set();
  let encima = null;

  function pintar() {
    nodos.forEach((n, i) => {
      const color = colorBase[i].clone();
      if (elegido && !resaltados.has(n.id)) color.lerp(blanco, 0.82);
      mallaNodos.setColorAt(i, color);
    });
    mallaNodos.instanceColor.needsUpdate = true;
    materialFondo.opacity = elegido ? 0.12 : 0.45;
    lineasActivas.geometry.dispose();
    lineasActivas.geometry = geometriaDe(elegido ? relaciones.get(elegido).map((r) => r.arista) : []);
    pedirEtiquetas();
  }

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

  function elegir(id, { volar = false } = {}) {
    const nodo = datos.nodos[id];
    if (!nodo) return;
    elegido = id;
    const propias = relaciones.get(id);
    resaltados = new Set([id, ...propias.map((r) => r.otro)]);
    pintar();
    rellenarFicha(id, nodo, propias);
    if (volar) volarA(id);
    history.replaceState(null, "", "#" + encodeURIComponent(id));
  }
  function soltar() {
    elegido = null;
    resaltados = new Set();
    pintar();
  }

  function rellenarFicha(id, nodo, propias) {
    ficha.replaceChildren();
    ficha.append(crear("p", "ficha-tipo", nodo.tipo), crear("h2", "", nodo.nombre));
    const temas = crear("p", "ficha-temas");
    temas.append("Aparece en ");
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
    if (!propias.length) return;
    ficha.append(crear("h3", "", propias.length === 1 ? "1 relación" : `${propias.length} relaciones`));
    const lista = crear("ul", "ficha-relaciones");
    propias.forEach(({ arista, otro, sentido }) => {
      const item = crear("li");
      const cabeza = crear("p", "relacion");
      const vecino = crear("button", "enlace", datos.nodos[otro].nombre);
      vecino.type = "button";
      vecino.addEventListener("click", () => elegir(otro, { volar: true }));
      if (sentido === "sale") cabeza.append(`${arista.tipo} `, vecino);
      else cabeza.append(vecino, ` ${arista.tipo} ${nodo.nombre}`);
      const fuente = crear("p", "de-donde");
      fuente.append("En ", enlaceTema(arista.tema, arista.diapositiva));
      item.append(cabeza, crear("p", "frase", arista.frase), fuente);
      lista.append(item);
    });
    ficha.append(lista);
  }

  // ---------- Cámara ----------
  const caja = new THREE.Box3();
  function encuadreCompleto() {
    caja.makeEmpty();
    for (const tema of Object.values(datos.temas)) {
      const centro = new THREE.Vector3().fromArray(tema.p);
      caja.expandByPoint(centro.clone().addScalar(radioTema));
      caja.expandByPoint(centro.clone().addScalar(-radioTema));
    }
    // Que quepa a lo ancho y a lo alto, con un margen para los títulos.
    const centro = caja.getCenter(new THREE.Vector3());
    const tamano = caja.getSize(new THREE.Vector3()).multiplyScalar(0.5 * 1.12);
    const tangente = Math.tan(THREE.MathUtils.degToRad(camara.fov / 2));
    const distancia = Math.max(tamano.y / tangente, tamano.x / (tangente * camara.aspect)) + tamano.z;
    return { objetivo: centro, distancia: Math.max(distancia, 80) };
  }

  let vuelo = null;
  function volarHacia(objetivo, posicion) {
    if (sinMovimiento) {
      controles.target.copy(objetivo);
      camara.position.copy(posicion);
      return;
    }
    vuelo = {
      t0: performance.now(),
      desdeObjetivo: controles.target.clone(),
      desdePosicion: camara.position.clone(),
      objetivo,
      posicion,
    };
  }
  function verTodo({ inmediato = false } = {}) {
    const { objetivo, distancia } = encuadreCompleto();
    const direccion = new THREE.Vector3(0, 0, 1);  // de frente: así viene orientado
    const posicion = objetivo.clone().addScaledVector(direccion, distancia);
    controles.maxDistance = distancia * 4;
    controles.minDistance = 15;
    if (inmediato) {
      controles.target.copy(objetivo);
      camara.position.copy(posicion);
    } else volarHacia(objetivo, posicion);
  }
  function volarA(id) {
    const objetivo = new THREE.Vector3().fromArray(datos.nodos[id].p);
    const direccion = camara.position.clone().sub(controles.target).normalize();
    volarHacia(objetivo, objetivo.clone().addScaledVector(direccion, radioTema * 1.6));
  }
  function acercar(factor) {
    const desde = camara.position.clone().sub(controles.target);
    const distancia = THREE.MathUtils.clamp(desde.length() * factor, controles.minDistance, controles.maxDistance);
    volarHacia(controles.target.clone(), controles.target.clone().addScaledVector(desde.normalize(), distancia));
  }

  document.querySelectorAll("[data-camara]").forEach((boton) => {
    boton.addEventListener("click", () => {
      const accion = boton.dataset.camara;
      if (accion === "acercar") acercar(0.7);
      else if (accion === "alejar") acercar(1.4);
      else if (accion === "inicio") verTodo();
      else {
        controles.autoRotate = !controles.autoRotate;
        boton.setAttribute("aria-pressed", String(controles.autoRotate));
      }
    });
  });

  // ---------- Puntero: elegir y pasar por encima ----------
  const rayo = new THREE.Raycaster();
  const puntero = new THREE.Vector2();
  function nodoBajo(evento) {
    const marco = renderer.domElement.getBoundingClientRect();
    puntero.set(
      ((evento.clientX - marco.left) / marco.width) * 2 - 1,
      -((evento.clientY - marco.top) / marco.height) * 2 + 1
    );
    rayo.setFromCamera(puntero, camara);
    const impacto = rayo.intersectObject(mallaNodos)[0];
    return impacto && visible[impacto.instanceId] ? ids[impacto.instanceId] : null;
  }
  let inicioPulsacion = null;
  renderer.domElement.addEventListener("pointerdown", (evento) => {
    inicioPulsacion = { x: evento.clientX, y: evento.clientY };
    vuelo = null;
  });
  renderer.domElement.addEventListener("pointerup", (evento) => {
    if (!inicioPulsacion || evento.button !== 0) return;
    const movido = Math.hypot(evento.clientX - inicioPulsacion.x, evento.clientY - inicioPulsacion.y) > 5;
    inicioPulsacion = null;
    if (movido) return;
    const id = nodoBajo(evento);
    if (id) elegir(id);
    else if (elegido) soltar();
  });
  renderer.domElement.addEventListener("pointermove", (evento) => {
    if (evento.buttons) return;
    const id = nodoBajo(evento);
    renderer.domElement.style.cursor = id ? "pointer" : "grab";
    if (id !== encima) {
      encima = id;
      pedirEtiquetas();
    }
  });
  renderer.domElement.addEventListener("pointerleave", () => {
    encima = null;
    pedirEtiquetas();
  });

  // ---------- Nombres sin solapes ----------
  // En cada fotograma en que se mueve la cámara se proyectan los nodos y se colocan los nombres
  // por orden de importancia. Un nombre solo se enseña si su rectángulo no pisa el de otro nombre
  // ni la esfera de otro nodo; si no cabe arriba, prueba debajo, a la derecha y a la izquierda.
  const medida = document.createElement("canvas").getContext("2d");
  medida.font = "600 13px Archivo Variable, Archivo, system-ui, sans-serif";
  const anchos = new Map(nodos.map((n) => [n.id, Math.ceil(medida.measureText(n.nombre).width) + 10]));
  medida.font = "800 15px Archivo Variable, Archivo, system-ui, sans-serif";
  const anchosTema = new Map(
    Object.entries(datos.temas).map(([id, t]) => [id, Math.ceil(medida.measureText(`Pieza ${t.pieza} · ${t.titulo}`).width) + 14])
  );
  const poolNodos = [];
  const poolTemas = [];
  function etiquetaDe(pool, i, clase) {
    if (!pool[i]) {
      pool[i] = crear("span", clase);
      capaEtiquetas.append(pool[i]);
    }
    return pool[i];
  }
  const ALTO_ETIQUETA = 20;
  const MAX_ETIQUETAS = 70;
  let etiquetasPendientes = true;
  function pedirEtiquetas() {
    etiquetasPendientes = true;
  }

  const proyectado = new THREE.Vector3();
  function proyectar(p, ancho, alto) {
    proyectado.fromArray(p).project(camara);
    if (proyectado.z < -1 || proyectado.z > 1) return null;
    return { x: (proyectado.x + 1) / 2 * ancho, y: (1 - proyectado.y) / 2 * alto, z: proyectado.z };
  }
  function radioEnPantalla(p, r, alto) {
    const distancia = camara.position.distanceTo(new THREE.Vector3().fromArray(p));
    return (r / distancia) * (alto / 2) / Math.tan(THREE.MathUtils.degToRad(camara.fov / 2));
  }
  const solapa = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

  function colocarEtiquetas() {
    const ancho = contenedor.clientWidth;
    const alto = contenedor.clientHeight;
    const ocupados = [];
    const dentro = (r) => r.x >= 2 && r.y >= 2 && r.x + r.w <= ancho - 2 && r.y + r.h <= alto - 2;

    // Las esferas de los nodos en pantalla son obstáculos para todos los nombres.
    const enPantalla = [];
    nodos.forEach((n, i) => {
      if (!visible[i]) return;
      const punto = proyectar(n.p, ancho, alto);
      if (!punto) return;
      const radio = Math.max(radioEnPantalla(n.p, n.r, alto), 2);
      enPantalla.push({ n, punto, radio });
      ocupados.push({ x: punto.x - radio, y: punto.y - radio, w: radio * 2, h: radio * 2, de: n.id });
    });
    const libre = (rect, propio) => dentro(rect) && !ocupados.some((o) => o.de !== propio && solapa(rect, o));

    // Títulos de los temas, encima de su esfera.
    let t = 0;
    for (const [temaId, tema] of Object.entries(datos.temas)) {
      const etiqueta = etiquetaDe(poolTemas, t++, "etiqueta-tema");
      const w = anchosTema.get(temaId);
      const activo = visible.some((v, i) => v && nodos[i].temas.includes(temaId));
      const centro = activo ? proyectar(tema.p, ancho, alto) : null;
      const radio = centro ? radioEnPantalla(tema.p, radioTema, alto) : 0;
      const rect = centro && [
        { x: centro.x - w / 2, y: centro.y - radio - 24, w, h: 22 },
        { x: centro.x - w / 2, y: centro.y + radio + 2, w, h: 22 },
        { x: centro.x - w / 2, y: centro.y - radio * 0.7 - 11, w, h: 22 },
      ].find((r) => libre(r, null));
      if (!rect) {
        etiqueta.hidden = true;
        continue;
      }
      ocupados.push(rect);
      etiqueta.hidden = false;
      etiqueta.textContent = `Pieza ${tema.pieza} · ${tema.titulo}`;
      etiqueta.style.color = tema.color;
      etiqueta.style.transform = `translate(${rect.x}px, ${rect.y}px)`;
    }

    // Nombres de los nodos, de más a menos importante.
    const prioridad = ({ n, radio }) =>
      (n.id === elegido ? 1e6 : 0) + (n.id === encima ? 5e5 : 0) + (resaltados.has(n.id) ? 1e5 : 0) +
      (n.temas.length > 1 ? 1e3 : 0) + n.g * 10 + radio;
    enPantalla.sort((a, b) => prioridad(b) - prioridad(a));
    let usados = 0;
    for (const { n, punto, radio } of enPantalla) {
      const obligada = n.id === elegido || n.id === encima;
      if (usados >= MAX_ETIQUETAS && !obligada) break;
      if (elegido && !resaltados.has(n.id) && !obligada) continue;
      const w = anchos.get(n.id);
      const opciones = [
        { x: punto.x - w / 2, y: punto.y - radio - ALTO_ETIQUETA - 2 },
        { x: punto.x - w / 2, y: punto.y + radio + 2 },
        { x: punto.x + radio + 3, y: punto.y - ALTO_ETIQUETA / 2 },
        { x: punto.x - radio - 3 - w, y: punto.y - ALTO_ETIQUETA / 2 },
      ].map((o) => ({ ...o, w, h: ALTO_ETIQUETA }));
      const sitio = opciones.find((o) => libre(o, n.id));
      if (!sitio) continue;
      ocupados.push(sitio);
      const etiqueta = etiquetaDe(poolNodos, usados++, "etiqueta-nodo");
      etiqueta.textContent = n.nombre;
      etiqueta.className = "etiqueta-nodo" + (n.id === elegido ? " elegida" : "") + (n.temas.length > 1 ? " puente" : "");
      etiqueta.dataset.id = n.id;
      etiqueta.hidden = false;
      etiqueta.style.transform = `translate(${sitio.x}px, ${sitio.y}px)`;
      etiqueta.style.opacity = String(THREE.MathUtils.clamp(1.6 - punto.z * 0.9, 0.55, 1));
    }
    for (let i = usados; i < poolNodos.length; i++) poolNodos[i].hidden = true;
  }

  // ---------- Bucle ----------
  function redimensionar() {
    const ancho = contenedor.clientWidth;
    const alto = contenedor.clientHeight;
    renderer.setSize(ancho, alto, false);
    camara.aspect = ancho / alto;
    camara.updateProjectionMatrix();
    pedirEtiquetas();
  }
  new ResizeObserver(redimensionar).observe(contenedor);
  controles.addEventListener("change", pedirEtiquetas);

  function fotograma(ahora) {
    if (vuelo) {
      const t = Math.min((ahora - vuelo.t0) / 650, 1);
      const suave = t * t * (3 - 2 * t);
      controles.target.lerpVectors(vuelo.desdeObjetivo, vuelo.objetivo, suave);
      camara.position.lerpVectors(vuelo.desdePosicion, vuelo.posicion, suave);
      if (t === 1) vuelo = null;
      pedirEtiquetas();
    }
    controles.update();
    // La niebla sigue a la cámara: lo lejano se aclara y da profundidad.
    const distancia = camara.position.distanceTo(controles.target);
    escena.fog.near = distancia * 0.6;
    escena.fog.far = distancia * 2.6;
    renderer.render(escena, camara);
    if (etiquetasPendientes) {
      etiquetasPendientes = false;
      colocarEtiquetas();
    }
    requestAnimationFrame(fotograma);
  }

  colocarInstancias();
  dibujarFondo();
  redimensionar();
  verTodo({ inmediato: true });
  pintar();
  requestAnimationFrame(fotograma);
  prepararBusquedaYLista(elegir);

  // ---------- Filtro por sala ----------
  filtroSala?.addEventListener("change", () => {
    const sala = filtroSala.value;
    nodos.forEach((n, i) => {
      visible[i] = !sala || n.temas.some((t) => datos.temas[t].sala === sala);
    });
    for (const [temaId, halo] of halos) halo.visible = !sala || datos.temas[temaId].sala === sala;
    if (elegido && !visible[indiceDe.get(elegido)]) soltar();
    colocarInstancias();
    dibujarFondo();
    pedirEtiquetas();
  });

  // Para las pruebas automáticas: dónde se ve cada nodo en pantalla.
  window.grafo3d = {
    enPantalla(id) {
      const punto = proyectar(datos.nodos[id].p, contenedor.clientWidth, contenedor.clientHeight);
      const marco = contenedor.getBoundingClientRect();
      return punto && { x: marco.left + punto.x, y: marco.top + punto.y };
    },
    get vuelo() {
      return Boolean(vuelo);
    },
    get distancia() {
      return camara.position.distanceTo(controles.target);
    },
  };

  const desdeEnlace = decodeURIComponent(location.hash.slice(1));
  if (desdeEnlace && datos.nodos[desdeEnlace]) elegir(desdeEnlace, { volar: true });

  // ---------- Búsqueda y lista ----------
  function prepararBusquedaYLista(alElegir) {
    const escoger = (id) => alElegir?.(id, { volar: true });
    document.querySelectorAll("[data-elegir]").forEach((boton) => {
      boton.addEventListener("click", () => {
        escoger(boton.dataset.elegir);
        contenedor.scrollIntoView({ behavior: sinMovimiento ? "auto" : "smooth", block: "center" });
      });
    });
    const normalizar = (texto) => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    const indice = Object.entries(datos.nodos).map(([id, n]) => ({ id, nombre: n.nombre, clave: normalizar(n.nombre) }));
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
        const item = document.createElement("li");
        const boton = document.createElement("button");
        boton.type = "button";
        boton.className = "enlace";
        boton.textContent = e.nombre;
        boton.setAttribute("role", "option");
        boton.addEventListener("click", () => {
          escoger(e.id);
          sugerencias.hidden = true;
        });
        item.append(boton);
        sugerencias.append(item);
      });
      if (!encontrados.length) {
        const item = document.createElement("li");
        item.className = "sin-resultados";
        item.textContent = "No hay ninguna entidad con ese nombre.";
        sugerencias.append(item);
      }
      sugerencias.hidden = false;
      return encontrados;
    }
    buscador?.addEventListener("input", buscar);
    buscador?.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") {
        evento.preventDefault();
        const [primero] = buscar();
        if (primero) {
          escoger(primero.id);
          sugerencias.hidden = true;
        }
      } else if (evento.key === "Escape") sugerencias.hidden = true;
    });
  }
}
