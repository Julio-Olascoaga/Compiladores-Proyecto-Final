/*
 * Prisma · controlador de la interfaz.
 * Conecta el editor, la API del motor de análisis (backend) y los paneles.
 */
"use strict";

(() => {
  const { $, $$ } = U;
  const CLAVE_GUARDADO = "prisma.codigo.v1";
  const FASES = ["resumen", "lexico", "sintactico", "semantico", "intermedio", "optimizacion"];

  const estado = {
    resultado: null,
    fase: "resumen",
    vistas: {},
    funcionIR: null,
    filtroDiag: "todos",
    filtroCategoria: null,
    busquedaToken: "",
    busquedaSimbolo: "",
    verBiblioteca: false,
    entrada: "",
    ejecucion: null,
    ejecucionVieja: false,
    archivo: "programa.c",
    solicitud: 0,
    arbol: null,
  };

  const editor = new Editor.EditorCodigo($("#editor"), {
    alCambiar: (texto) => {
      guardarLocal(texto);
      $("#archivo-actual").classList.add("modificado");
      if (estado.ejecucion) estado.ejecucionVieja = true;
      if ($("#en-vivo").checked) analizarEnVivo();
    },
    alSoltar: (archivo) => abrirArchivo(archivo),
  });

  /* ------------------------------------------------------------------ API */
  async function solicitar(ruta, opciones) {
    const r = await fetch(ruta, opciones);
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(datos.error || `Error ${r.status}`);
    return datos;
  }

  async function analizar({ ejecutar = true, barrido = true } = {}) {
    const id = ++estado.solicitud;
    const boton = $("#boton-analizar");
    if (ejecutar) boton.classList.add("trabajando");
    mostrarCarga(true);
    try {
      const resultado = await solicitar("/api/analizar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ codigo: editor.valor, entrada: estado.entrada, ejecutar }),
      });
      if (id !== estado.solicitud) return;       // llegó una respuesta más nueva
      estado.resultado = resultado;
      if (ejecutar) {
        estado.ejecucion = resultado.ejecucion || null;
        estado.ejecucionVieja = false;
      }
      if (barrido) animarEspectro();
      actualizarTodo();
    } catch (error) {
      if (id !== estado.solicitud) return;
      U.avisar(error instanceof TypeError
        ? "No hay conexión con el motor de Prisma. Verifique que la terminal con «python prisma.py» siga abierta."
        : error.message, 5000);
    } finally {
      if (id === estado.solicitud) {
        boton.classList.remove("trabajando");
        mostrarCarga(false);
      }
    }
  }

  const analizarEnVivo = U.debounce(() => analizar({ ejecutar: false, barrido: false }), 650);

  function mostrarCarga(si) {
    let barra = $(".cargando-barra");
    if (si && !barra) {
      barra = document.createElement("div");
      barra.className = "cargando-barra";
      $("#resultados").appendChild(barra);
    } else if (!si && barra) {
      barra.remove();
    }
  }

  function animarEspectro() {
    const e = $("#espectro");
    e.classList.remove("barrido");
    void e.offsetWidth;
    e.classList.add("barrido");
  }

  /* ------------------------------------------------------------------ actualización */
  function actualizarTodo() {
    const r = estado.resultado;
    actualizarEspectro(r);
    actualizarDiagnosticos(r);
    editor.setDiagnosticos(r?.diagnosticos || [], r?.lexico?.lineas_excluidas || []);
    estado.arbol = null;
    pintarPanel(estado.fase);
  }

  function actualizarEspectro(r) {
    const metricaResumen = $("#metrica-resumen");
    if (!r) { metricaResumen.textContent = "Sin analizar"; return; }
    const s = r.resumen;
    metricaResumen.textContent = s.errores
      ? `${U.plural(s.errores, "error", "errores")}${s.advertencias ? ", " + U.plural(s.advertencias, "advertencia") : ""}`
      : s.advertencias ? `Válido · ${U.plural(s.advertencias, "advertencia")}` : "Programa válido";
    r.fases.forEach((f) => {
      const boton = $(`.fase[data-fase="${f.clave}"]`);
      if (!boton) return;
      boton.querySelector(".fase-metrica").textContent = f.estado === "omitida" ? "omitida" : (f.metrica || "—");
      const marca = boton.querySelector(".fase-estado");
      marca.className = "fase-estado " + f.estado;
      marca.textContent = f.estado === "errores" ? f.errores
        : f.estado === "advertencias" ? f.advertencias
        : f.estado === "ok" ? "✓" : f.estado === "fallo" ? "!" : "";
      marca.title = f.estado === "errores" ? U.plural(f.errores, "error", "errores")
        : f.estado === "advertencias" ? U.plural(f.advertencias, "advertencia")
        : f.estado === "ok" ? "Sin problemas" : f.estado === "omitida" ? "Fase omitida" : "";
    });
  }

  function actualizarDiagnosticos(r) {
    const lista = r?.diagnosticos || [];
    const cuentas = { error: 0, advertencia: 0, nota: 0 };
    lista.forEach((d) => { cuentas[d.severidad] = (cuentas[d.severidad] || 0) + 1; });
    $("#cuenta-todos").textContent = lista.length;
    $("#cuenta-error").textContent = cuentas.error;
    $("#cuenta-advertencia").textContent = cuentas.advertencia;
    $("#cuenta-nota").textContent = cuentas.nota;
    const visibles = lista.filter((d) => estado.filtroDiag === "todos" || d.severidad === estado.filtroDiag);
    const ol = $("#lista-diagnosticos");
    if (!r) {
      ol.innerHTML = `<li class="vacio-diag">Los errores y advertencias aparecerán aquí, enlazados con su línea.</li>`;
      return;
    }
    if (!visibles.length) {
      ol.innerHTML = lista.length
        ? `<li class="vacio-diag">No hay diagnósticos de este tipo.</li>`
        : `<li class="vacio-diag"><svg viewBox="0 0 18 18"><circle cx="9" cy="9" r="8" fill="var(--exito)"/><path d="M5 9.3l2.6 2.6L13 6.5" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>El programa no tiene errores ni advertencias en ninguna fase.</li>`;
      return;
    }
    ol.innerHTML = visibles.map((d) => `
      <li class="diag" data-linea="${d.linea}" data-columna="${d.columna}" style="--fc:${U.COLOR_FASE[d.fase] || "var(--grafito)"}">
        ${U.iconoSeveridad(d.severidad)}
        <span class="diag-pos">${d.linea}:${d.columna}</span>
        <span class="diag-mensaje">${U.esc(d.mensaje)}</span>
        <span class="diag-meta"><span class="diag-fase">${U.esc(U.NOMBRE_FASE[d.fase] || d.fase)}</span>${d.sugerencia ? `<span class="diag-sugerencia">${U.esc(d.sugerencia)}</span>` : ""}</span>
      </li>`).join("");
  }

  /* ------------------------------------------------------------------ paneles */
  function cambiarFase(fase) {
    if (!FASES.includes(fase)) return;
    estado.fase = fase;
    $$(".fase").forEach((b) => b.classList.toggle("activa", b.dataset.fase === fase));
    $$(".panel").forEach((p) => { p.hidden = p.dataset.panel !== fase; });
    pintarPanel(fase);
  }

  function pintarPanel(fase) {
    const panel = $(`.panel[data-panel="${fase}"]`);
    const desplazamiento = panel.scrollTop;
    panel.innerHTML = Paneles[fase](estado.resultado, estado);
    panel.scrollTop = desplazamiento;
    if (fase === "sintactico" && estado.resultado?.sintactico) {
      const lienzo = $("#lienzo-arbol", panel);
      if (lienzo) {
        estado.arbol = new Arbol.VisorArbol(lienzo, estado.resultado.sintactico.arbol, {
          alSeleccionar: (n) => editor.irALinea(n.linea, 1),
        });
      }
    }
  }

  /* Delegación de eventos dentro de los paneles */
  const resultados = $("#resultados");
  resultados.addEventListener("click", (e) => {
    const t = e.target;
    const vista = t.closest(".segmentado button");
    if (vista) {
      const grupo = vista.parentElement.dataset.vistas;
      estado.vistas[grupo] = vista.dataset.vista;
      pintarPanel(estado.fase);
      return;
    }
    const ir = t.closest("[data-ir]");
    if (ir) { cambiarFase(ir.dataset.ir); return; }
    const funcion = t.closest("[data-funcion]");
    if (funcion) { estado.funcionIR = funcion.dataset.funcion; pintarPanel(estado.fase); return; }
    const chip = t.closest("[data-categoria]");
    if (chip) {
      estado.filtroCategoria = estado.filtroCategoria === chip.dataset.categoria ? null : chip.dataset.categoria;
      pintarPanel("lexico");
      return;
    }
    if (t.id === "boton-ejecutar") {
      estado.entrada = $("#entrada-estandar")?.value || "";
      analizar({ ejecutar: true, barrido: false });
      return;
    }
    const enlace = t.closest("[data-linea]");
    if (enlace && enlace.dataset.linea) {
      editor.irALinea(Number(enlace.dataset.linea), Number(enlace.dataset.columna || 1));
    }
  });
  resultados.addEventListener("input", (e) => {
    if (e.target.id === "buscar-token") {
      estado.busquedaToken = e.target.value;
      refrescarConFoco("buscar-token");
    } else if (e.target.id === "buscar-simbolo") {
      estado.busquedaSimbolo = e.target.value;
      refrescarConFoco("buscar-simbolo");
    } else if (e.target.id === "entrada-estandar") {
      estado.entrada = e.target.value;
    }
  });
  resultados.addEventListener("change", (e) => {
    if (e.target.id === "ver-biblioteca") {
      estado.verBiblioteca = e.target.checked;
      pintarPanel("semantico");
    }
  });

  const refrescarConFoco = U.debounce((id) => {
    const campo = document.getElementById(id);
    const pos = campo ? campo.selectionStart : 0;
    pintarPanel(estado.fase);
    const nuevo = document.getElementById(id);
    if (nuevo) { nuevo.focus(); nuevo.setSelectionRange(pos, pos); }
  }, 160);

  /* ------------------------------------------------------------------ diagnósticos */
  $("#lista-diagnosticos").addEventListener("click", (e) => {
    const li = e.target.closest(".diag");
    if (!li) return;
    $$(".diag.seleccionado").forEach((x) => x.classList.remove("seleccionado"));
    li.classList.add("seleccionado");
    editor.irALinea(Number(li.dataset.linea), Number(li.dataset.columna));
  });
  $("#filtros-diagnostico").addEventListener("click", (e) => {
    const b = e.target.closest(".filtro");
    if (!b) return;
    estado.filtroDiag = b.dataset.sev;
    $$(".filtro").forEach((x) => x.classList.toggle("activo", x === b));
    actualizarDiagnosticos(estado.resultado);
  });

  // Divisor redimensionable entre editor y diagnósticos
  (() => {
    const divisor = $("#divisor");
    const columna = $(".columna-fuente");
    let inicio = null;
    divisor.addEventListener("pointerdown", (e) => {
      inicio = { y: e.clientY, alto: $(".diagnosticos").getBoundingClientRect().height };
      divisor.setPointerCapture(e.pointerId);
    });
    divisor.addEventListener("pointermove", (e) => {
      if (!inicio) return;
      const total = columna.getBoundingClientRect().height;
      const alto = Math.min(total - 160, Math.max(90, inicio.alto - (e.clientY - inicio.y)));
      columna.style.setProperty("--alto-diag", `${alto}px`);
    });
    divisor.addEventListener("pointerup", () => { inicio = null; });
  })();

  /* ------------------------------------------------------------------ archivos y ejemplos */
  function guardarLocal(texto) {
    try { localStorage.setItem(CLAVE_GUARDADO, JSON.stringify({ texto, archivo: estado.archivo })); } catch (_) { /* sin almacenamiento */ }
  }

  function cargarCodigo(texto, nombre) {
    estado.archivo = nombre;
    estado.ejecucion = null;
    estado.funcionIR = null;
    estado.filtroCategoria = null;
    estado.entrada = sugerirEntrada(nombre);
    $("#archivo-actual").textContent = nombre;
    $("#archivo-actual").classList.remove("modificado");
    editor.valor = texto;
    guardarLocal(texto);
    analizar({ ejecutar: true });
  }

  function sugerirEntrada(nombre) {
    if (/calculadora/.test(nombre)) return "1 8 5\n4 9 0\n4 9 3\n0\n";
    return "";
  }

  function abrirArchivo(archivo) {
    if (archivo.size > 1024 * 1024) { U.avisar("El archivo es demasiado grande (máximo 1 MB)."); return; }
    const lector = new FileReader();
    lector.onload = () => cargarCodigo(String(lector.result), archivo.name);
    lector.onerror = () => U.avisar("No se pudo leer el archivo.");
    lector.readAsText(archivo, "utf-8");
  }

  $("#boton-abrir").addEventListener("click", () => $("#archivo").click());
  $("#archivo").addEventListener("change", (e) => {
    const archivo = e.target.files?.[0];
    if (archivo) abrirArchivo(archivo);
    e.target.value = "";
  });

  async function cargarEjemplos() {
    try {
      const ejemplos = await solicitar("/api/ejemplos");
      $("#lista-ejemplos").innerHTML = ejemplos.map((x) => `
        <button role="menuitem" data-ejemplo="${U.esc(x.archivo)}">
          <span class="ej-titulo">${U.esc(x.titulo)}</span>
          ${x.descripcion ? `<span class="ej-desc">${U.esc(x.descripcion)}</span>` : ""}
          <span class="ej-archivo">${U.esc(x.archivo)}</span>
        </button>`).join("");
      return ejemplos;
    } catch (_) {
      return [];
    }
  }

  async function abrirEjemplo(archivo) {
    try {
      const datos = await solicitar(`/api/ejemplos/${encodeURIComponent(archivo)}`);
      cargarCodigo(datos.codigo, datos.archivo);
    } catch (error) {
      U.avisar(error.message);
    }
  }

  const menu = $("#menu-ejemplos");
  $("#boton-ejemplos").addEventListener("click", (e) => {
    e.stopPropagation();
    const abierto = menu.classList.toggle("abierto");
    $("#boton-ejemplos").setAttribute("aria-expanded", String(abierto));
  });
  document.addEventListener("click", (e) => {
    if (!menu.contains(e.target)) {
      menu.classList.remove("abierto");
      $("#boton-ejemplos").setAttribute("aria-expanded", "false");
    }
  });
  $("#lista-ejemplos").addEventListener("click", (e) => {
    const b = e.target.closest("[data-ejemplo]");
    if (!b) return;
    menu.classList.remove("abierto");
    abrirEjemplo(b.dataset.ejemplo);
  });

  /* ------------------------------------------------------------------ otros controles */
  $("#boton-analizar").addEventListener("click", () => analizar({ ejecutar: true }));
  $("#espectro").addEventListener("click", (e) => {
    const b = e.target.closest(".fase");
    if (b) cambiarFase(b.dataset.fase);
  });
  $("#ir-resumen").addEventListener("click", (e) => { e.preventDefault(); cambiarFase("resumen"); });
  $("#boton-reporte").addEventListener("click", () => {
    if (!estado.resultado) { U.avisar("Analice un programa antes de exportar el reporte."); return; }
    Reporte.descargar(estado.resultado, editor.valor, estado.archivo, estado.ejecucion);
    U.avisar("Reporte descargado. Ábralo en el navegador para imprimirlo o guardarlo como PDF.");
  });
  $("#boton-acerca").addEventListener("click", mostrarAcerca);

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      analizar({ ejecutar: true });
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      U.descargar(estado.archivo || "programa.c", editor.valor, "text/x-c");
    }
    if (e.altKey && /^[0-5]$/.test(e.key)) {
      e.preventDefault();
      cambiarFase(FASES[Number(e.key)]);
    }
  });

  async function mostrarAcerca() {
    let equipo = {};
    try { equipo = await solicitar("/api/equipo"); } catch (_) { /* opcional */ }
    const integrantes = (equipo.integrantes || []).map((n) => `<div>${U.esc(n)}</div>`).join("");
    $("#contenido-acerca").innerHTML = `
      <h2>${U.esc(equipo.proyecto || "Prisma · Analizador de código C")}</h2>
      <p class="subtitulo">Proyecto final de ${U.esc(equipo.materia || "Compiladores")}</p>
      <dl>
        ${equipo.institucion ? `<dt>Institución</dt><dd>${U.esc(equipo.institucion)}</dd>` : ""}
        ${equipo.profesor ? `<dt>Profesor</dt><dd>${U.esc(equipo.profesor)}</dd>` : ""}
        ${equipo.periodo ? `<dt>Periodo</dt><dd>${U.esc(equipo.periodo)}</dd>` : ""}
        ${integrantes ? `<dt>Integrantes</dt><dd>${integrantes}</dd>` : ""}
      </dl>
      <div class="arquitectura">
        <b>Arquitectura</b>
        <p style="margin:6px 0 0">Motor de análisis en Python (sin dependencias externas) expuesto por una API HTTP con JSON; interfaz web en HTML, CSS y JavaScript sin bibliotecas, que funciona sin conexión a Internet.</p>
        <ol>
          <li>Análisis léxico: escáner escrito a mano (autómata finito) y preprocesador.</li>
          <li>Análisis sintáctico: descendente recursivo con recuperación de errores; genera el AST.</li>
          <li>Análisis semántico: tabla de símbolos con ámbitos y verificación de tipos.</li>
          <li>Código intermedio: código de tres direcciones en cuádruplas y bloques básicos.</li>
          <li>Optimización: técnicas locales y globales con análisis de variables vivas.</li>
        </ol>
      </div>`;
    $("#dialogo-acerca").showModal();
  }

  /* ------------------------------------------------------------------ inicio */
  (async () => {
    actualizarDiagnosticos(null);
    pintarPanel("resumen");
    const ejemplos = await cargarEjemplos();
    let guardado = null;
    try { guardado = JSON.parse(localStorage.getItem(CLAVE_GUARDADO) || "null"); } catch (_) { guardado = null; }
    if (guardado && guardado.texto && guardado.texto.trim()) {
      cargarCodigo(guardado.texto, guardado.archivo || "programa.c");
    } else if (ejemplos.length) {
      abrirEjemplo(ejemplos[0].archivo);
    }
  })();
})();
