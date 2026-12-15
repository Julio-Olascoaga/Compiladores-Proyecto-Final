/* Utilidades compartidas de la interfaz. */
"use strict";

const U = (() => {
  const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

  function esc(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
  }

  /** Plantillas HTML seguras: los valores interpolados se escapan salvo que sean U.crudo(). */
  function html(partes, ...valores) {
    let salida = partes[0];
    valores.forEach((v, i) => {
      if (v && v.__crudo) salida += v.texto;
      else if (Array.isArray(v)) salida += v.map((x) => (x && x.__crudo ? x.texto : esc(x))).join("");
      else salida += esc(v);
      salida += partes[i + 1];
    });
    return { __crudo: true, texto: salida, toString() { return salida; } };
  }

  const crudo = (texto) => ({ __crudo: true, texto: String(texto), toString() { return String(texto); } });

  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

  function numero(n) {
    return new Intl.NumberFormat("es-MX").format(n);
  }

  function plural(n, singular, plural) {
    return `${numero(n)} ${n === 1 ? singular : plural || singular + "s"}`;
  }

  function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  }

  let temporizadorAviso;
  function avisar(texto, ms = 2600) {
    const el = $("#aviso");
    el.textContent = texto;
    el.hidden = false;
    clearTimeout(temporizadorAviso);
    temporizadorAviso = setTimeout(() => { el.hidden = true; }, ms);
  }

  function descargar(nombre, contenido, tipo = "text/plain") {
    const blob = new Blob([contenido], { type: `${tipo};charset=utf-8` });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const COLOR_FASE = {
    "léxica": "var(--f1)", "preprocesador": "var(--f1)", "sintáctica": "var(--f2)",
    "semántica": "var(--f3)", "código intermedio": "var(--f4)", "optimización": "var(--f5)",
  };

  const NOMBRE_FASE = {
    "léxica": "Léxico", "preprocesador": "Preprocesador", "sintáctica": "Sintáctico",
    "semántica": "Semántico", "código intermedio": "Código intermedio", "optimización": "Optimización",
  };

  function iconoSeveridad(sev) {
    if (sev === "error")
      return crudo(`<svg class="diag-icono" viewBox="0 0 14 14" aria-label="error"><circle cx="7" cy="7" r="6.2" fill="var(--error)"/><path d="M4.6 4.6l4.8 4.8M9.4 4.6 4.6 9.4" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></svg>`);
    if (sev === "advertencia")
      return crudo(`<svg class="diag-icono" viewBox="0 0 14 14" aria-label="advertencia"><path d="M7 1.2 13.2 12.4H.8z" fill="#E3A21A" stroke="#E3A21A" stroke-linejoin="round"/><path d="M7 5.2v3.4" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><circle cx="7" cy="10.4" r=".9" fill="#fff"/></svg>`);
    return crudo(`<svg class="diag-icono" viewBox="0 0 14 14" aria-label="nota"><circle cx="7" cy="7" r="6.2" fill="#8E95B8"/><path d="M7 6.2v4" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><circle cx="7" cy="4.1" r=".9" fill="#fff"/></svg>`);
  }

  return { esc, html, crudo, $, $$, numero, plural, debounce, avisar, descargar, COLOR_FASE, NOMBRE_FASE, iconoSeveridad };
})();
