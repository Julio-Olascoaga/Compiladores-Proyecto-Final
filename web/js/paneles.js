/*
 * Paneles de resultados: uno por fase del compilador, más el resumen.
 * Cada función recibe el resultado del análisis (JSON del backend) y el
 * estado de la interfaz, y devuelve el HTML del panel.
 */
"use strict";

const Paneles = (() => {
  const { esc, numero, plural } = U;

  const COLOR_CATEGORIA = {
    "Palabra reservada": "#7C4DDB",
    "Identificador": "#2D6BE0",
    "Constante entera": "#0E9384",
    "Constante real": "#33B5A0",
    "Constante de carácter": "#B26A00",
    "Cadena literal": "#D18E07",
    "Operador": "#4A5068",
    "Delimitador": "#A3A9BF",
    "Directiva del preprocesador": "#E0532F",
  };
  const LIMITE_FILAS = 1500;

  const segmentado = (fase, vista, opciones) =>
    `<div class="segmentado" role="tablist" data-vistas="${fase}">${opciones.map(([clave, nombre]) =>
      `<button role="tab" data-vista="${clave}" class="${clave === vista ? "activo" : ""}">${esc(nombre)}</button>`).join("")}</div>`;

  const metrica = (valor, nombre) =>
    `<div class="metrica"><span class="metrica-valor">${valor}</span><span class="metrica-nombre">${esc(nombre)}</span></div>`;

  const cabecera = (num, color, titulo, intro) =>
    `<div class="panel-cabecera"><div><h2 style="--c:${color}">${num ? `<span class="num">${num}</span>` : ""}${esc(titulo)}</h2>` +
    `${intro ? `<p class="panel-intro">${intro}</p>` : ""}</div></div>`;

  const notaFase = (color, html) => `<div class="nota-fase" style="--c:${color}">${html}</div>`;

  function sinResultado(titulo) {
    return `<div class="vacio"><h2>${esc(titulo)}</h2><p>Escriba un programa en el editor o elija uno de los ejemplos y presione <b>Analizar</b>.</p></div>`;
  }

  /* ====================================================================== resumen */
  function resumen(r, e) {
    if (!r) {
      return `<div class="vacio">
        <h2>Prisma descompone un programa en C en las cinco fases de un compilador</h2>
        <p>Escriba o pegue un programa en el editor, ábralo desde un archivo .c (también puede arrastrarlo) o elija uno de los <b>Ejemplos</b>. Luego presione <b>Analizar</b> o <kbd>Ctrl</kbd> + <kbd>Enter</kbd>.</p>
      </div>`;
    }
    const s = r.resumen;
    const conErrores = r.fases.filter((f) => f.errores > 0).map((f) => f.nombre.toLowerCase());
    const titular = s.errores === 0
      ? `<h2 class="titular-estado ok">Programa válido</h2><span class="titular-detalle">${s.advertencias ? plural(s.advertencias, "advertencia") : "sin advertencias"} · ${numero(s.lineas)} líneas analizadas en ${numero(Math.round(s.tiempo_ms))} ms</span>`
      : `<h2 class="titular-estado">${plural(s.errores, "error", "errores")}</h2><span class="titular-detalle">en ${conErrores.join(", ") || "el análisis"}${s.advertencias ? " · " + plural(s.advertencias, "advertencia") : ""}</span>`;

    const lx = r.lexico || {}, sx = r.sintactico || {}, se = r.semantico || {}, ir = r.intermedio || {}, op = r.optimizacion || {};
    const simbolos = (se.simbolos || []).filter((x) => !x.biblioteca).length;
    const bloques = ir.disponible ? ir.funciones.reduce((n, f) => n + f.bloques.length, 0) : null;
    const filas = [
      ["Líneas de código", s.lineas], ["Comentarios", lx.comentarios], ["Tokens", lx.tokens?.length],
      ["Identificadores distintos", lx.identificadores?.length], ["Macros definidas", lx.macros?.length],
      ["Nodos del AST", sx.nodos], ["Profundidad del AST", sx.profundidad], ["Funciones", sx.funciones],
      ["Sentencias", sx.sentencias], ["Símbolos", se.simbolos ? simbolos : undefined],
      ["Ámbitos", se.ambitos?.length], ["Instrucciones de tres direcciones", ir.disponible ? ir.total : undefined],
      ["Temporales", ir.disponible ? ir.temporales : undefined], ["Bloques básicos", bloques ?? undefined],
      ["Instrucciones optimizadas", op.disponible ? op.despues : undefined],
      ["Reducción por optimización", op.disponible ? op.reduccion + " %" : undefined],
      ["Tiempo de análisis", Math.round(s.tiempo_ms - (r.tiempos?.ejecucion || 0)) + " ms"],
    ].filter(([, v]) => v !== undefined && v !== null)
      .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(typeof v === "number" ? numero(v) : v)}</dd></div>`).join("");

    return `
      <div class="titular">${titular}</div>
      <p class="panel-intro">Las cinco fases se ejecutan en orden sobre el programa del editor. Elija una fase en la barra superior para ver su resultado; cada error de la lista de diagnósticos lleva a su línea en el código.</p>
      <h3>Ficha del programa</h3>
      <dl class="ficha">${filas}</dl>
      <h3>Ejecución en la máquina virtual <small>el código intermedio se ejecuta para comprobar que la traducción es correcta</small></h3>
      ${ejecucion(r, e)}`;
  }

  function ejecucion(r, e) {
    const puede = r.ok && r.intermedio?.disponible && r.intermedio.funciones.some((f) => f.nombre === "main");
    const ej = e.ejecucion;
    let consola;
    if (!puede) {
      consola = `<pre class="consola"><span class="fin">${r.ok ? "El programa no define main; no hay nada que ejecutar." : "Corrija los errores para poder ejecutar el programa."}</span></pre>`;
    } else if (!ej) {
      consola = `<pre class="consola"><span class="fin">Presione «Ejecutar» para correr el programa.</span></pre>`;
    } else if (ej.error_interno) {
      consola = `<pre class="consola"><span class="falla">${esc(ej.error_interno)}</span></pre>`;
    } else {
      const o = ej.original;
      consola = `<pre class="consola">${esc(o.salida)}${o.truncada ? "\n…" : ""}${o.error ? `<span class="falla">${o.salida && !o.salida.endsWith("\n") ? "\n" : ""}✗ ${esc(o.error)}</span>` : ""}<span class="fin">— el programa terminó con código ${esc(o.codigo)} tras ${numero(o.pasos)} instrucciones</span></pre>`;
    }
    let verificacion = "";
    if (puede && ej && ej.original) {
      const a = ej.original.pasos, b = ej.optimizado.pasos;
      const red = a ? ((a - b) / a * 100).toFixed(1) : "0.0";
      verificacion = `<div class="verificacion">${ej.coinciden
        ? `<span class="ok">✓ El código optimizado produce la misma salida</span>`
        : `<span class="mal">✗ La salida del código optimizado difiere</span>`}
        <span>Instrucciones ejecutadas: ${numero(a)} → ${numero(b)} (−${red} %)</span>
        ${e.ejecucionVieja ? `<span>El código cambió desde esta ejecución.</span>` : ""}</div>`;
    }
    return `<div class="ejecucion">
      <div>
        <label class="campo-etiqueta" for="entrada-estandar">Entrada estándar (stdin)</label>
        <textarea class="entrada-estandar" id="entrada-estandar" spellcheck="false" placeholder="Valores separados por espacios o saltos de línea">${esc(e.entrada)}</textarea>
        <div style="margin-top:8px"><button class="boton-claro" id="boton-ejecutar" ${puede ? "" : "disabled"}>Ejecutar programa</button></div>
      </div>
      <div><span class="campo-etiqueta">Salida del programa</span>${consola}${verificacion}</div>
    </div>`;
  }

  /* ====================================================================== léxico */
  function lexico(r, e) {
    if (!r?.lexico) return sinResultado("Análisis léxico");
    const lx = r.lexico;
    const vista = e.vistas.lexico || "tokens";
    const errores = r.fases[0].errores;
    let cuerpo = "";
    if (vista === "tokens") {
      const cats = Object.entries(lx.conteo);
      const filtro = e.filtroCategoria;
      const busqueda = (e.busquedaToken || "").toLowerCase();
      const tokens = lx.tokens.filter((t) => (!filtro || t.categoria === filtro) &&
        (!busqueda || t.lexema.toLowerCase().includes(busqueda)));
      const filas = tokens.slice(0, LIMITE_FILAS).map((t) =>
        `<tr class="enlazable" data-linea="${t.linea}" data-columna="${t.columna}"><td class="num tenue">${t.n}</td>` +
        `<td><span class="lexema">${esc(t.lexema.length > 60 ? t.lexema.slice(0, 58) + "…" : t.lexema)}</span></td>` +
        `<td class="cat"><i style="--cc:${COLOR_CATEGORIA[t.categoria] || "#999"}"></i>${esc(t.categoria)}</td>` +
        `<td>${esc(t.descripcion)}</td><td class="num">${t.linea}</td><td class="num">${t.columna}</td>` +
        `<td class="cod">${t.valor !== undefined ? esc(t.valor) : ""}</td></tr>`).join("");
      cuerpo = `
        <div class="barra-herramientas">
          <input class="buscador" id="buscar-token" type="search" placeholder="Buscar lexema…" value="${esc(e.busquedaToken || "")}">
          ${cats.map(([c, n]) => `<button class="chip ${filtro === c ? "activo" : filtro ? "apagado" : ""}" data-categoria="${esc(c)}" style="--cc:${COLOR_CATEGORIA[c] || "#999"}"><i></i>${esc(c)} <b>${numero(n)}</b></button>`).join("")}
        </div>
        <div class="tabla-marco"><table class="tabla"><thead><tr><th class="num">#</th><th>Lexema</th><th>Categoría</th><th>Descripción</th><th class="num">Línea</th><th class="num">Col.</th><th>Valor</th></tr></thead>
        <tbody>${filas || `<tr><td colspan="7" class="tenue">No hay tokens que coincidan.</td></tr>`}</tbody></table>
        ${tokens.length > LIMITE_FILAS ? `<div class="mas-filas">Se muestran ${numero(LIMITE_FILAS)} de ${numero(tokens.length)} tokens; use la búsqueda o los filtros.</div>` : ""}</div>`;
    } else if (vista === "identificadores") {
      cuerpo = `<p class="panel-intro">Tabla de identificadores reconocidos por el escáner (antes de saber si son variables, funciones o tipos; eso lo decide el análisis semántico).</p>
        <div class="tabla-marco"><table class="tabla"><thead><tr><th>Identificador</th><th class="num">Apariciones</th><th>Líneas</th></tr></thead><tbody>
        ${lx.identificadores.map((i) => `<tr class="enlazable" data-linea="${i.lineas[0]}"><td><span class="lexema">${esc(i.nombre)}</span></td><td class="num">${i.apariciones}</td><td class="tenue">${esc(i.lineas.join(", "))}</td></tr>`).join("") || `<tr><td colspan="3" class="tenue">Sin identificadores.</td></tr>`}
        </tbody></table></div>`;
    } else {
      const enc = lx.encabezados.map((h) => `<tr class="enlazable" data-linea="${h.linea}"><td class="cod">${esc(h.sistema ? `<${h.nombre}>` : `"${h.nombre}"`)}</td><td class="num">${h.linea}</td><td>${esc(h.estado)}</td></tr>`).join("");
      const mac = lx.macros.map((m) => `<tr class="enlazable" data-linea="${m.linea}"><td class="cod">${esc(m.firma)}</td><td class="cod">${esc(m.cuerpo)}</td><td class="num">${m.linea}</td><td class="num">${m.usos}</td></tr>`).join("");
      cuerpo = `
        <p class="panel-intro">El preprocesador procesa las directivas antes del análisis sintáctico: inserta los encabezados de la biblioteca estándar, expande las macros y descarta las líneas excluidas por la compilación condicional. El análisis sintáctico recibe ${numero(lx.tokens_tras_preprocesar)} tokens del programa después de la expansión.</p>
        <h3>Encabezados incluidos</h3>
        <div class="tabla-marco libre"><table class="tabla"><thead><tr><th>Encabezado</th><th class="num">Línea</th><th>Estado</th></tr></thead><tbody>${enc || `<tr><td colspan="3" class="tenue">El programa no incluye encabezados.</td></tr>`}</tbody></table></div>
        <h3>Macros definidas</h3>
        <div class="tabla-marco libre"><table class="tabla"><thead><tr><th>Macro</th><th>Reemplazo</th><th class="num">Línea</th><th class="num">Expansiones</th></tr></thead><tbody>${mac || `<tr><td colspan="4" class="tenue">El programa no define macros.</td></tr>`}</tbody></table></div>
        <h3>Compilación condicional</h3>
        <p>${lx.lineas_excluidas.length ? `Líneas excluidas: ${esc(compactarLineas(lx.lineas_excluidas))}. Se muestran atenuadas en el editor.` : "Ninguna línea quedó excluida."}</p>`;
    }
    return cabecera(1, "var(--f1)", "Análisis léxico",
      "El escáner recorre el texto carácter por carácter, como un autómata finito, y agrupa los caracteres en <b>tokens</b>: palabras reservadas, identificadores, constantes, cadenas, operadores y delimitadores. Descarta espacios y comentarios.") +
      `<div class="metricas">${metrica(numero(lx.tokens.length), "tokens")}${metrica(numero(Object.keys(lx.conteo).length), "categorías")}${metrica(numero(lx.identificadores.length), "identificadores distintos")}${metrica(numero(lx.comentarios), "comentarios")}${metrica(numero(lx.macros.length), "macros")}${metrica(errores ? `<span style="color:var(--error)">${errores}</span>` : "0", "errores léxicos")}</div>
      <div class="barra-herramientas">${segmentado("lexico", vista, [["tokens", "Tabla de tokens"], ["identificadores", "Identificadores"], ["preprocesador", "Preprocesador"]])}</div>
      ${cuerpo}`;
  }

  function compactarLineas(lineas) {
    const rangos = [];
    let ini = null, ant = null;
    for (const n of lineas) {
      if (ini === null) { ini = ant = n; continue; }
      if (n === ant + 1) { ant = n; continue; }
      rangos.push(ini === ant ? `${ini}` : `${ini}–${ant}`);
      ini = ant = n;
    }
    if (ini !== null) rangos.push(ini === ant ? `${ini}` : `${ini}–${ant}`);
    return rangos.join(", ");
  }

  /* ====================================================================== sintáctico */
  function sintactico(r, e) {
    if (!r?.sintactico) return sinResultado("Análisis sintáctico");
    const sx = r.sintactico;
    const vista = e.vistas.sintactico || "grafico";
    const errores = r.fases[1].errores;
    const aviso = errores
      ? notaFase("var(--f2)", `<strong>El analizador encontró ${plural(errores, "error sintáctico", "errores sintácticos")}.</strong> Se recuperó en modo pánico (descartando tokens hasta un punto de sincronización como «;» o «}») para seguir revisando el resto del programa; las construcciones con errores no aparecen en el árbol.`)
      : "";
    return cabecera(2, "var(--f2)", "Análisis sintáctico",
      "Un analizador <b>descendente recursivo</b> comprueba que la secuencia de tokens respete la gramática de C y construye el <b>árbol de sintaxis abstracta</b> (AST). Cada nodo muestra su tipo, calculado después por el análisis semántico.") +
      `<div class="metricas">${metrica(numero(sx.nodos), "nodos")}${metrica(numero(sx.profundidad), "niveles de profundidad")}${metrica(numero(sx.funciones), "funciones")}${metrica(numero(sx.declaraciones_globales), "declaraciones globales")}${metrica(numero(sx.sentencias), "sentencias")}${metrica(errores ? `<span style="color:var(--error)">${errores}</span>` : "0", "errores sintácticos")}</div>
      ${aviso}
      <div class="barra-herramientas">${segmentado("sintactico", vista, [["grafico", "Árbol"], ["esquema", "Esquema"]])}</div>
      ${vista === "grafico"
        ? `<div class="lienzo" id="lienzo-arbol"></div><div class="leyenda">${Arbol.leyenda()}</div>`
        : `<div class="esquema" id="esquema-arbol">${Arbol.esquema(sx.arbol)}</div>`}`;
  }

  /* ====================================================================== semántico */
  function semantico(r, e) {
    if (!r?.semantico) return sinResultado("Análisis semántico");
    const se = r.semantico;
    const vista = e.vistas.semantico || "simbolos";
    const errores = r.fases[2].errores, avisos = r.fases[2].advertencias;
    const propios = se.simbolos.filter((s) => !s.biblioteca);
    let cuerpo = "";
    if (vista === "simbolos") {
      const busqueda = (e.busquedaSimbolo || "").toLowerCase();
      const lista = (e.verBiblioteca ? se.simbolos : propios)
        .filter((s) => !busqueda || s.nombre.toLowerCase().includes(busqueda) || s.tipo.toLowerCase().includes(busqueda));
      const filas = lista.slice(0, LIMITE_FILAS).map((s) => `
        <tr class="${s.linea ? "enlazable" : ""}" data-linea="${s.linea || ""}">
          <td><span class="lexema">${esc(s.nombre)}</span>${s.biblioteca ? `<span class="etiqueta-bib">${esc(s.origen)}</span>` : ""}</td>
          <td>${esc(s.categoria)}${s.almacenamiento ? ` <span class="tenue">(${esc(s.almacenamiento)})</span>` : ""}${s.categoria === "función" && !s.definida && !s.biblioteca ? ` <span class="tenue">(prototipo)</span>` : ""}</td>
          <td class="cod">${esc(s.tipo)}</td>
          <td>${esc(s.ambito)}</td>
          <td class="num">${s.linea || "—"}</td>
          <td class="tenue">${esc(s.usos.length ? (s.usos.length > 8 ? s.usos.slice(0, 8).join(", ") + "…" : s.usos.join(", ")) : "—")}</td>
          <td class="num">${s.tamano ?? ""}</td>
          <td class="num">${s.desplazamiento ?? (s.valor !== undefined ? "= " + esc(s.valor) : "")}</td>
        </tr>`).join("");
      cuerpo = `
        <div class="barra-herramientas">
          <input class="buscador" id="buscar-simbolo" type="search" placeholder="Buscar por nombre o tipo…" value="${esc(e.busquedaSimbolo || "")}">
          <label class="casilla"><input type="checkbox" id="ver-biblioteca" ${e.verBiblioteca ? "checked" : ""}> Incluir la biblioteca estándar (${numero(se.simbolos.length - propios.length)})</label>
        </div>
        <div class="tabla-marco"><table class="tabla"><thead><tr><th>Nombre</th><th>Categoría</th><th>Tipo</th><th>Ámbito</th><th class="num">Línea</th><th>Usos (líneas)</th><th class="num">Bytes</th><th class="num">Desplaz. / valor</th></tr></thead>
        <tbody>${filas || `<tr><td colspan="8" class="tenue">No hay símbolos que mostrar.</td></tr>`}</tbody></table></div>
        <p class="panel-intro" style="margin-top:10px">El desplazamiento es la posición relativa de la variable dentro del registro de activación de su función (o del segmento de datos, si es global), respetando la alineación de cada tipo. Modelo de datos LP64: int 4 bytes, long y punteros 8.</p>`;
    } else if (vista === "ambitos") {
      cuerpo = `<p class="panel-intro">Cada bloque { } abre un ámbito nuevo. La búsqueda de un nombre empieza en el ámbito actual y sube por la cadena hasta el global (alcance léxico).</p>
        <div class="ambitos">${se.ambitos.map((a) => `<div class="ambito" style="padding-left:${a.nivel * 22}px"><span class="a-nombre">${esc(a.nombre)}</span><span class="a-meta">nivel ${a.nivel} · ${plural(a.simbolos, "símbolo")}${a.linea ? " · línea " + a.linea : ""}</span></div>`).join("")}</div>`;
    } else if (vista === "memoria") {
      cuerpo = se.estructuras.length
        ? `<p class="panel-intro">Disposición en memoria de cada estructura: el desplazamiento de cada miembro se alinea a su tamaño; las zonas rayadas son relleno (padding) que inserta el compilador.</p>${se.estructuras.map(disposicion).join("")}`
        : `<p class="vacio">El programa no define estructuras ni uniones.</p>`;
    } else {
      cuerpo = `<div class="tabla-marco libre"><table class="tabla"><thead><tr><th>Firma</th><th class="num">Línea</th><th>Estado</th><th class="num">Referencias</th></tr></thead><tbody>
        ${se.funciones.map((f) => `<tr class="enlazable" data-linea="${f.linea}"><td class="cod">${esc(f.firma)}</td><td class="num">${f.linea}</td><td>${f.definida ? "definida" : "solo declarada"}</td><td class="num">${f.llamadas}</td></tr>`).join("") || `<tr><td colspan="4" class="tenue">Sin funciones.</td></tr>`}
        </tbody></table></div>`;
    }
    const aviso = se.parcial ? notaFase("var(--f3)", `<strong>Análisis parcial.</strong> El programa tiene errores léxicos o sintácticos, así que algunas declaraciones no llegaron a esta fase y pueden aparecer errores derivados de ellos.`) : "";
    return cabecera(3, "var(--f3)", "Análisis semántico",
      "Verifica el <b>significado</b> del programa: que cada nombre esté declarado en su ámbito, que los tipos de las operaciones sean compatibles y que cada construcción aparezca en un contexto válido. Construye la <b>tabla de símbolos</b>.") +
      `<div class="metricas">${metrica(numero(propios.length), "símbolos")}${metrica(numero(se.ambitos.length), "ámbitos")}${metrica(numero(se.funciones.length), "funciones")}${metrica(numero(se.estructuras.length), "estructuras")}${metrica(errores ? `<span style="color:var(--error)">${errores}</span>` : "0", "errores semánticos")}${metrica(avisos ? `<span style="color:var(--aviso)">${avisos}</span>` : "0", "advertencias")}</div>
      ${aviso}
      <div class="barra-herramientas">${segmentado("semantico", vista, [["simbolos", "Tabla de símbolos"], ["ambitos", "Ámbitos"], ["memoria", "Estructuras en memoria"], ["funciones", "Funciones"]])}</div>
      ${cuerpo}`;
  }

  const PALETA_MEMORIA = ["#2D6BE0", "#0E9384", "#7C4DDB", "#D18E07", "#E0532F", "#4A5068"];
  function disposicion(s) {
    const total = s.tamano || 1;
    const celdas = [];
    let cursor = 0;
    const campos = [...s.campos].sort((a, b) => a.desplazamiento - b.desplazamiento);
    const esUnion = s.nombre.startsWith("union");
    campos.forEach((c, i) => {
      const tam = c.tamano || 0;
      if (!esUnion && c.desplazamiento > cursor) {
        celdas.push(`<div class="memoria-celda relleno" style="flex:${c.desplazamiento - cursor}" title="Relleno de ${c.desplazamiento - cursor} bytes"><b>·</b><span>${c.desplazamiento - cursor} B</span></div>`);
      }
      if (!esUnion || i === 0) {
        celdas.push(`<div class="memoria-celda" style="flex:${Math.max(tam, 1)};background:${PALETA_MEMORIA[i % PALETA_MEMORIA.length]}" title="${esc(c.tipo)} ${esc(c.nombre)} · desplazamiento ${c.desplazamiento} · ${tam} bytes"><b>${esc(c.nombre)}</b><span>${tam} B</span></div>`);
      }
      cursor = Math.max(cursor, c.desplazamiento + tam);
    });
    if (!esUnion && cursor < total) celdas.push(`<div class="memoria-celda relleno" style="flex:${total - cursor}" title="Relleno final"><b>·</b><span>${total - cursor} B</span></div>`);
    const detalle = campos.map((c) => `${c.tipo} ${c.nombre} @${c.desplazamiento}`).join(" · ");
    return `<div class="memoria"><div class="memoria-titulo"><b>${esc(s.nombre)}</b><span class="tenue">${total} bytes · alineación ${s.alineacion}${esUnion ? " · todos los miembros comparten el desplazamiento 0" : ""}</span></div>
      <div class="memoria-barra">${celdas.join("")}</div>
      <div class="memoria-escala"><span>0</span><span>${esc(detalle)}</span><span>${total}</span></div></div>`;
  }

  /* ====================================================================== código intermedio */
  function listado(instrucciones, cambios) {
    let n = 0;
    return `<div class="listado">${instrucciones.map((q) => {
      const tipo = q.op === "etiqueta" ? "etiqueta" : (q.op === "func" || q.op === "endfunc") ? "funcion"
        : (q.op === "goto" || q.op.startsWith("if")) ? "salto" : "";
      const real = !tipo || tipo === "salto";
      const num = real ? ++n : "";
      const sangria = tipo === "etiqueta" || tipo === "funcion" ? "" : "    ";
      return `<div class="q ${tipo}${cambios && cambios.has(q.texto) ? " cambio" : ""}"><span class="q-n">${num}</span><span class="q-t">${sangria}${esc(q.texto)}${q.comentario ? `<span class="comentario">   // ${esc(q.comentario)}</span>` : ""}</span>` +
        `${q.linea ? `<span class="q-l" data-linea="${q.linea}">l. ${q.linea}</span>` : "<span></span>"}</div>`;
    }).join("")}</div>`;
  }

  function selectorFunciones(funciones, actual) {
    return `<div class="funciones-ir">${funciones.map((f) => `<button class="funcion-ir ${f.nombre === actual ? "activo" : ""}" data-funcion="${esc(f.nombre)}">${esc(f.nombre)}</button>`).join("")}</div>`;
  }

  function intermedio(r, e) {
    if (!r) return sinResultado("Código intermedio");
    const ir = r.intermedio;
    const intro = "Traduce el árbol anotado a <b>código de tres direcciones</b>: cada instrucción tiene a lo sumo un operador y tres operandos (dos argumentos y un resultado), y se representa como una <b>cuádrupla</b>. Las condiciones usan código de saltos con evaluación en cortocircuito.";
    if (!ir || !ir.disponible) {
      return cabecera(4, "var(--f4)", "Código intermedio", intro) +
        notaFase("var(--f4)", `<strong>Fase omitida.</strong> ${esc(ir?.motivo || "El análisis previo no terminó.")}`);
    }
    const vista = e.vistas.intermedio || "tac";
    const nombre = ir.funciones.some((f) => f.nombre === e.funcionIR) ? e.funcionIR
      : (ir.funciones.find((f) => f.nombre === "main") || ir.funciones[0]).nombre;
    const f = ir.funciones.find((x) => x.nombre === nombre);
    let cuerpo;
    if (vista === "tac") {
      cuerpo = listado(f.instrucciones);
    } else if (vista === "cuadruplas") {
      let n = 0;
      cuerpo = `<div class="tabla-marco"><table class="tabla"><thead><tr><th class="num">#</th><th>Operador</th><th>Argumento 1</th><th>Argumento 2</th><th>Resultado</th><th>Tipo</th><th class="num">Línea</th></tr></thead><tbody>
        ${f.instrucciones.filter((q) => q.op !== "func" && q.op !== "endfunc").map((q) => `<tr class="${q.linea ? "enlazable" : ""}" data-linea="${q.linea || ""}"><td class="num tenue">${q.op === "etiqueta" ? "" : ++n}</td><td class="cod">${esc(q.op)}</td><td class="cod">${esc(q.arg1)}</td><td class="cod">${esc(q.arg2)}</td><td class="cod">${esc(q.res)}</td><td class="tenue">${esc(q.tipo || "")}</td><td class="num">${q.linea || ""}</td></tr>`).join("")}
        </tbody></table></div>`;
    } else {
      cuerpo = `<p class="panel-intro">Un <b>bloque básico</b> es una secuencia de instrucciones sin saltos internos: se entra por la primera y se sale por la última. Los líderes son la primera instrucción, los destinos de salto y las instrucciones que siguen a un salto. Las flechas punteadas a la izquierda son saltos hacia atrás (ciclos).</p>
        <div class="cfg-marco">${Grafo.dibujar(f.bloques)}</div>`;
    }
    const bloques = ir.funciones.reduce((s, x) => s + x.bloques.length, 0);
    return cabecera(4, "var(--f4)", "Código intermedio", intro) +
      `<div class="metricas">${metrica(numero(ir.total), "instrucciones")}${metrica(numero(ir.temporales), "temporales")}${metrica(numero(ir.funciones.length), "funciones")}${metrica(numero(bloques), "bloques básicos")}</div>
      <div class="barra-herramientas">${segmentado("intermedio", vista, [["tac", "Tres direcciones"], ["cuadruplas", "Cuádruplas"], ["bloques", "Bloques básicos"]])}</div>
      ${selectorFunciones(ir.funciones, nombre)}
      ${cuerpo}`;
  }

  /* ====================================================================== optimización */
  function optimizacion(r, e) {
    if (!r) return sinResultado("Optimización");
    const op = r.optimizacion;
    const intro = "Mejora el código intermedio sin cambiar lo que hace el programa. Dentro de cada bloque básico aplica plegado y propagación de constantes, propagación de copias, simplificación algebraica, reducción de fuerza y eliminación de subexpresiones comunes. Sobre el grafo de flujo, con análisis de flujo de datos (<b>expresiones disponibles</b> y <b>variables vivas</b>), elimina subexpresiones comunes entre bloques, código inalcanzable y código muerto.";
    if (!op || !op.disponible) {
      return cabecera(5, "var(--f5)", "Optimización", intro) +
        notaFase("var(--f5)", `<strong>Fase omitida.</strong> ${esc(op?.motivo || "El análisis previo no terminó.")}`);
    }
    const vista = e.vistas.optimizacion || "comparacion";
    const nombre = op.funciones.some((f) => f.nombre === e.funcionIR) ? e.funcionIR
      : (op.funciones.find((f) => f.nombre === "main") || op.funciones[0]).nombre;
    const fo = op.funciones.find((x) => x.nombre === nombre);
    const fi = r.intermedio.funciones.find((x) => x.nombre === nombre);
    const tecnicas = Object.entries(op.por_tecnica);
    const maximo = Math.max(1, ...tecnicas.map(([, n]) => n));
    const ej = e.ejecucion && e.ejecucion.original ? e.ejecucion : null;

    let cuerpo;
    if (vista === "comparacion") {
      const originales = new Set(fi.instrucciones.map((q) => q.texto));
      const nuevas = new Set(fo.instrucciones.filter((q) => !originales.has(q.texto)).map((q) => q.texto));
      cuerpo = `<div class="lado-a-lado">
        <div><h4>Antes · ${plural(fo.antes, "instrucción", "instrucciones")}</h4>${listado(fi.instrucciones)}</div>
        <div><h4>Después · ${plural(fo.despues, "instrucción", "instrucciones")}</h4>${listado(fo.instrucciones, nuevas)}</div>
      </div>`;
    } else if (vista === "registro") {
      const filas = op.registro.filter((x) => x.funcion === nombre);
      cuerpo = filas.length
        ? `<div class="tabla-marco registro"><table class="tabla"><thead><tr><th class="num">#</th><th>Técnica</th><th class="num">Línea</th><th>Antes</th><th></th><th>Después</th></tr></thead><tbody>
          ${filas.map((x, i) => `<tr class="enlazable" data-linea="${x.linea || ""}"><td class="num tenue">${i + 1}</td><td class="tecnica-nombre">${esc(x.tecnica)}</td><td class="num">${x.linea || ""}</td><td class="cod">${esc(x.antes)}</td><td class="flecha-cambio">→</td><td class="cod">${esc(x.despues)}</td></tr>`).join("")}
          </tbody></table></div>`
        : `<p class="vacio">No se aplicó ninguna optimización en «${esc(nombre)}».</p>`;
    } else {
      cuerpo = `<div class="cfg-marco">${Grafo.dibujar(fo.bloques)}</div>`;
    }
    const verificacion = ej
      ? metrica(`${numero(ej.original.pasos)} <small>→ ${numero(ej.optimizado.pasos)}</small>`, ej.coinciden ? "instrucciones ejecutadas (misma salida ✓)" : "instrucciones ejecutadas (¡salida distinta!)")
      : "";
    return cabecera(5, "var(--f5)", "Optimización", intro) +
      `<div class="metricas">${metrica(`${numero(op.antes)} <small>→ ${numero(op.despues)}</small>`, "instrucciones")}${metrica(`−${op.reduccion} <small>%</small>`, "reducción del código")}${metrica(numero(op.registro.length), "transformaciones aplicadas")}${verificacion}</div>
      <h3>Técnicas aplicadas</h3>
      ${tecnicas.length ? `<div class="tecnicas">${tecnicas.map(([t, n]) => `<div class="tecnica"><span>${esc(t)}</span><span class="tecnica-barra"><i style="width:${(n / maximo * 100).toFixed(1)}%"></i></span><b>${n}</b></div>`).join("")}</div>`
        : `<p>El código ya era óptimo para las técnicas implementadas.</p>`}
      <div class="barra-herramientas" style="margin-top:22px">${segmentado("optimizacion", vista, [["comparacion", "Antes y después"], ["registro", "Registro de cambios"], ["bloques", "Bloques optimizados"]])}</div>
      ${selectorFunciones(op.funciones, nombre)}
      ${cuerpo}`;
  }

  return { resumen, lexico, sintactico, semantico, intermedio, optimizacion, COLOR_CATEGORIA };
})();
