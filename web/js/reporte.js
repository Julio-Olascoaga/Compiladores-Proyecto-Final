/*
 * Exportación del análisis como un documento HTML autónomo, listo para
 * imprimir o guardar como PDF desde el navegador.
 */
"use strict";

const Reporte = (() => {
  const { esc, numero } = U;

  function arbolTexto(n, prefijo = "", ultimo = true, raiz = true) {
    const linea = (raiz ? "" : prefijo + (ultimo ? "└─ " : "├─ ")) +
      (n.rol ? `${n.rol}: ` : "") + n.etiqueta + (n.tipo ? ` : ${n.tipo}` : "") + (n.linea ? `   (l. ${n.linea})` : "");
    const hijos = n.hijos || [];
    const siguiente = raiz ? "" : prefijo + (ultimo ? "   " : "│  ");
    return [linea, ...hijos.map((h, i) => arbolTexto(h, siguiente, i === hijos.length - 1, false))].join("\n");
  }

  function tabla(encabezados, filas) {
    return `<table><thead><tr>${encabezados.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${
      filas.map((f) => `<tr>${f.map((c) => `<td>${esc(c ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  async function generar(r, codigo, archivo, ejecucion) {
    let equipo = {};
    try { equipo = await (await fetch("/api/equipo")).json(); } catch (_) { /* opcional */ }
    const fecha = new Date().toLocaleString("es-MX", { dateStyle: "long", timeStyle: "short" });
    const s = r.resumen;
    const secciones = [];

    secciones.push(`<section><h2>1. Resumen</h2>
      <p class="estado">${s.errores ? `${numero(s.errores)} errores y ${numero(s.advertencias)} advertencias` : `Programa válido · ${numero(s.advertencias)} advertencias`}</p>
      ${tabla(["Fase", "Estado", "Resultado", "Errores", "Advertencias", "Tiempo (ms)"],
        r.fases.map((f) => [f.nombre, f.estado, f.metrica, f.errores, f.advertencias, f.estado === "omitida" ? "—" : f.tiempo_ms]))}</section>`);

    secciones.push(`<section><h2>2. Código fuente</h2><pre class="codigo">${
      codigo.split("\n").map((l, i) => `<span class="ln">${String(i + 1).padStart(4)}</span>  ${esc(l)}`).join("\n")}</pre></section>`);

    secciones.push(`<section><h2>3. Diagnósticos</h2>${r.diagnosticos.length
      ? tabla(["Línea", "Col.", "Severidad", "Fase", "Mensaje", "Sugerencia"],
        r.diagnosticos.map((d) => [d.linea, d.columna, d.severidad, d.fase, d.mensaje, d.sugerencia]))
      : "<p>Sin errores ni advertencias.</p>"}</section>`);

    if (r.lexico) {
      const lx = r.lexico;
      secciones.push(`<section><h2>4. Análisis léxico</h2>
        <p>${numero(lx.tokens.length)} tokens · ${numero(lx.identificadores.length)} identificadores distintos · ${numero(lx.comentarios)} comentarios.</p>
        ${tabla(["Categoría", "Cantidad"], Object.entries(lx.conteo))}
        <h3>Tabla de tokens</h3>
        ${tabla(["#", "Lexema", "Categoría", "Descripción", "Línea", "Col.", "Valor"],
          lx.tokens.slice(0, 3000).map((t) => [t.n, t.lexema, t.categoria, t.descripcion, t.linea, t.columna, t.valor ?? ""]))}
        ${lx.macros.length ? `<h3>Macros</h3>${tabla(["Macro", "Reemplazo", "Línea", "Expansiones"], lx.macros.map((m) => [m.firma, m.cuerpo, m.linea, m.usos]))}` : ""}
      </section>`);
    }
    if (r.sintactico) {
      secciones.push(`<section><h2>5. Análisis sintáctico</h2>
        <p>${numero(r.sintactico.nodos)} nodos · profundidad ${r.sintactico.profundidad} · ${numero(r.sintactico.funciones)} funciones · ${numero(r.sintactico.sentencias)} sentencias.</p>
        <h3>Árbol de sintaxis abstracta</h3><pre class="codigo arbol">${esc(arbolTexto(r.sintactico.arbol))}</pre></section>`);
    }
    if (r.semantico) {
      const se = r.semantico;
      secciones.push(`<section><h2>6. Análisis semántico</h2>
        <h3>Tabla de símbolos</h3>
        ${tabla(["Nombre", "Categoría", "Tipo", "Ámbito", "Línea", "Usos", "Bytes", "Desplaz./valor"],
          se.simbolos.filter((x) => !x.biblioteca).map((x) => [x.nombre, x.categoria, x.tipo, x.ambito, x.linea, x.usos.join(", "), x.tamano ?? "", x.desplazamiento ?? x.valor ?? ""]))}
        <h3>Ámbitos</h3>${tabla(["Ámbito", "Nivel", "Línea", "Símbolos"], se.ambitos.map((a) => [a.nombre, a.nivel, a.linea || "", a.simbolos]))}
        ${se.estructuras.length ? `<h3>Estructuras</h3>${se.estructuras.map((x) => `<p><b>${esc(x.nombre)}</b> · ${x.tamano} bytes</p>${tabla(["Miembro", "Tipo", "Desplazamiento", "Bytes"], x.campos.map((c) => [c.nombre, c.tipo, c.desplazamiento, c.tamano]))}`).join("")}` : ""}
      </section>`);
    }
    if (r.intermedio?.disponible) {
      const ir = r.intermedio;
      secciones.push(`<section><h2>7. Código intermedio</h2>
        <p>${numero(ir.total)} instrucciones de tres direcciones · ${numero(ir.temporales)} temporales.</p>
        <pre class="codigo">${esc(ir.funciones.map((f) => f.instrucciones.map((q) =>
          (q.op === "etiqueta" || q.op === "func" || q.op === "endfunc" ? "" : "    ") + q.texto).join("\n")).join("\n\n"))}</pre>
        <h3>Cuádruplas</h3>
        ${tabla(["Función", "Operador", "Arg. 1", "Arg. 2", "Resultado", "Línea"],
          ir.funciones.flatMap((f) => f.instrucciones.filter((q) => q.op !== "func" && q.op !== "endfunc").map((q) => [f.nombre, q.op, q.arg1, q.arg2, q.res, q.linea || ""])))}
      </section>`);
    }
    if (r.optimizacion?.disponible) {
      const op = r.optimizacion;
      secciones.push(`<section><h2>8. Optimización</h2>
        <p>${numero(op.antes)} → ${numero(op.despues)} instrucciones (reducción de ${op.reduccion} %).</p>
        ${tabla(["Técnica", "Aplicaciones"], Object.entries(op.por_tecnica))}
        <h3>Código optimizado</h3>
        <pre class="codigo">${esc(op.funciones.map((f) => f.instrucciones.map((q) =>
          (q.op === "etiqueta" || q.op === "func" || q.op === "endfunc" ? "" : "    ") + q.texto).join("\n")).join("\n\n"))}</pre>
        <h3>Registro de transformaciones</h3>
        ${tabla(["Técnica", "Función", "Línea", "Antes", "Después"], op.registro.map((x) => [x.tecnica, x.funcion, x.linea, x.antes, x.despues]))}
      </section>`);
    }
    if (ejecucion?.original) {
      const o = ejecucion.original;
      secciones.push(`<section><h2>9. Ejecución en la máquina virtual</h2>
        ${ejecucion.entrada ? `<h3>Entrada estándar</h3><pre class="codigo">${esc(ejecucion.entrada)}</pre>` : ""}
        <h3>Salida</h3><pre class="codigo">${esc(o.salida)}${o.error ? "\n✗ " + esc(o.error) : ""}</pre>
        <p>Código de salida ${esc(o.codigo)}. Instrucciones ejecutadas: ${numero(o.pasos)} (original) y ${numero(ejecucion.optimizado.pasos)} (optimizado). ${ejecucion.coinciden ? "Ambas versiones producen la misma salida." : "Las salidas difieren."}</p>
      </section>`);
    }

    const integrantes = (equipo.integrantes || []).map(esc).join("<br>");
    return `<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Reporte de análisis · ${esc(archivo)}</title>
<style>
  body { font: 11pt/1.5 "Latin Modern Roman", "LM Roman 10", "Palatino Linotype", Palatino, Georgia, serif; color: #1B1F36; max-width: 920px; margin: 40px auto; padding: 0 28px; }
  h1 { font-weight: 400; font-size: 30pt; margin: 0; }
  h2 { font-weight: 400; font-size: 18pt; border-bottom: 1px solid #C9CDDA; padding-bottom: 4px; margin-top: 34px; }
  h3 { font-size: 12pt; margin: 18px 0 6px; }
  .portada { border-bottom: 3px solid; border-image: linear-gradient(90deg, #7C4DDB, #2D6BE0, #0E9384, #D18E07, #E0532F) 1; padding-bottom: 18px; margin-bottom: 10px; }
  .portada p { margin: 2px 0; color: #4A5068; }
  .estado { font-size: 15pt; }
  table { border-collapse: collapse; width: 100%; font: 9pt/1.35 "Fira Sans", "Segoe UI", sans-serif; margin: 6px 0 10px; }
  th, td { border-bottom: 1px solid #E1E4EC; padding: 3px 6px; text-align: left; vertical-align: top; }
  th { background: #F2F3F8; }
  pre.codigo { font: 8.8pt/1.45 "DejaVu Sans Mono", Consolas, monospace; background: #F6F7FA; border: 1px solid #E1E4EC; padding: 10px 12px; white-space: pre-wrap; }
  .ln { color: #9AA0B8; }
  @media print { body { margin: 0; max-width: none; } section { break-inside: auto; } h2 { break-after: avoid; } }
</style></head><body>
<div class="portada">
  <h1>Reporte de análisis</h1>
  <p><b>${esc(archivo)}</b> · ${esc(fecha)} · Prisma ${esc(r.version)}</p>
  ${equipo.materia ? `<p>${esc(equipo.materia)}${equipo.institucion ? " · " + esc(equipo.institucion) : ""}${equipo.profesor ? " · " + esc(equipo.profesor) : ""}</p>` : ""}
  ${integrantes ? `<p>${integrantes}</p>` : ""}
</div>
${secciones.join("\n")}
</body></html>`;
  }

  async function descargar(r, codigo, archivo, ejecucion) {
    const htmlTexto = await generar(r, codigo, archivo, ejecucion);
    const base = (archivo || "programa").replace(/\.[^.]+$/, "");
    U.descargar(`reporte-${base}.html`, htmlTexto, "text/html");
  }

  return { descargar, generar };
})();
