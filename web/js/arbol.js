/*
 * Visor del árbol de sintaxis abstracta (AST) en SVG.
 * Distribución «por ancho de subárbol»: cada nodo ocupa al menos el ancho de
 * sus hijos y queda centrado sobre ellos. Permite contraer ramas, desplazar
 * (arrastrar) y acercar (rueda del ratón).
 */
"use strict";

const Arbol = (() => {
  const ALTO_NODO = 40;
  const NIVEL = 82;
  const SEPARACION = 16;

  const CATEGORIA = {
    Programa: "decl", Funcion: "decl", Parametro: "decl", Declaracion: "decl", Variable: "decl",
    Typedef: "decl", DefinicionStruct: "decl", Miembro: "decl", DefinicionEnum: "decl", Enumerador: "decl",
    Bloque: "sent", If: "sent", While: "sent", DoWhile: "sent", For: "sent", Switch: "sent", Case: "sent",
    Default: "sent", Break: "sent", Continue: "sent", Return: "sent", Goto: "sent", Etiqueta: "sent",
    SentenciaExpresion: "sent", Vacia: "sent",
    Identificador: "hoja", Constante: "hoja", Cadena: "hoja",
  };
  const COLORES = { decl: "#2D6BE0", sent: "#7C4DDB", expr: "#0E9384", hoja: "#B26A00", error: "#C8283C" };
  const NOMBRES = { decl: "Declaraciones", sent: "Sentencias", expr: "Expresiones", hoja: "Identificadores y literales" };

  const lienzoMedida = document.createElement("canvas").getContext("2d");
  function medir(texto, fuente) {
    lienzoMedida.font = fuente;
    return lienzoMedida.measureText(texto).width;
  }

  function categoria(n) {
    return CATEGORIA[n.clase] || (n.clase === "Error" ? "error" : "expr");
  }

  function prepararNodos(raiz) {
    let id = 0;
    let total = 0;
    (function recorrer(n, profundidad) {
      n._id = id++;
      n._prof = profundidad;
      total++;
      (n.hijos || []).forEach((h) => recorrer(h, profundidad + 1));
    })(raiz, 0);
    // En programas grandes se contraen las expresiones profundas al inicio.
    if (total > 140) {
      (function contraer(n) {
        if (n._prof >= 4 && n.hijos && categoria(n) !== "sent" && categoria(n) !== "decl") n._contraido = true;
        if (total > 400 && n._prof >= 3 && n.clase === "Bloque") n._contraido = true;
        (n.hijos || []).forEach(contraer);
      })(raiz);
    }
    return total;
  }

  class VisorArbol {
    constructor(contenedor, raiz, opciones = {}) {
      this.contenedor = contenedor;
      this.raiz = raiz;
      this.opciones = opciones;
      this.total = prepararNodos(raiz);
      this.vista = { x: 20, y: 24, k: 1 };
      this.seleccionado = null;
      contenedor.innerHTML = `
        <div class="lienzo-controles">
          <button data-accion="acercar" title="Acercar">+</button>
          <button data-accion="alejar" title="Alejar">−</button>
          <button data-accion="ajustar" title="Ajustar a la vista">⤢</button>
          <button data-accion="expandir" title="Expandir todo">⊞</button>
          <button data-accion="contraer" title="Contraer al nivel de sentencias">⊟</button>
        </div>
        <svg xmlns="http://www.w3.org/2000/svg"><g class="vista"></g></svg>
        <div class="lienzo-ayuda">Arrastre para desplazar · rueda para acercar · clic en ⊕ para expandir · clic en un nodo para ver su línea</div>`;
      this.svg = contenedor.querySelector("svg");
      this.g = contenedor.querySelector(".vista");
      this._eventos();
      this.dibujar();
      this.ajustar(true);
    }

    _eventos() {
      let arrastre = null;
      this.svg.addEventListener("pointerdown", (e) => {
        if (e.target.closest(".nodo")) return;
        arrastre = { x: e.clientX, y: e.clientY, vx: this.vista.x, vy: this.vista.y };
        this.svg.setPointerCapture(e.pointerId);
      });
      this.svg.addEventListener("pointermove", (e) => {
        if (!arrastre) return;
        this.vista.x = arrastre.vx + (e.clientX - arrastre.x);
        this.vista.y = arrastre.vy + (e.clientY - arrastre.y);
        this._transformar();
      });
      const soltar = () => { arrastre = null; };
      this.svg.addEventListener("pointerup", soltar);
      this.svg.addEventListener("pointercancel", soltar);
      this.svg.addEventListener("wheel", (e) => {
        e.preventDefault();
        const r = this.svg.getBoundingClientRect();
        this.zoom(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - r.left, e.clientY - r.top);
      }, { passive: false });
      this.svg.addEventListener("click", (e) => {
        const conmutar = e.target.closest(".conmutar");
        const nodo = e.target.closest(".nodo");
        if (!nodo) return;
        const n = this.indice.get(Number(nodo.dataset.id));
        if (!n) return;
        if (conmutar) {
          n._contraido = !n._contraido;
          this.dibujar();
          return;
        }
        this.seleccionado = n._id;
        U.$$(".nodo.seleccionado", this.g).forEach((x) => x.classList.remove("seleccionado"));
        nodo.classList.add("seleccionado");
        if (n.linea) this.opciones.alSeleccionar?.(n);
      });
      this.contenedor.querySelector(".lienzo-controles").addEventListener("click", (e) => {
        const accion = e.target.closest("button")?.dataset.accion;
        const r = this.svg.getBoundingClientRect();
        if (accion === "acercar") this.zoom(1.2, r.width / 2, r.height / 2);
        if (accion === "alejar") this.zoom(1 / 1.2, r.width / 2, r.height / 2);
        if (accion === "ajustar") this.ajustar(false);
        if (accion === "expandir" || accion === "contraer") {
          (function recorrer(n) {
            n._contraido = accion === "contraer" ? (n._prof >= 3 && !!n.hijos && categoria(n) !== "decl") : false;
            (n.hijos || []).forEach(recorrer);
          })(this.raiz);
          this.dibujar();
          this.ajustar(false);
        }
      });
    }

    zoom(factor, cx, cy) {
      const k = Math.min(2.5, Math.max(0.12, this.vista.k * factor));
      const f = k / this.vista.k;
      this.vista.x = cx - (cx - this.vista.x) * f;
      this.vista.y = cy - (cy - this.vista.y) * f;
      this.vista.k = k;
      this._transformar();
    }

    ajustar(inicial) {
      const r = this.svg.getBoundingClientRect();
      if (!r.width || !this.limites) return;
      const { ancho, alto } = this.limites;
      let k = Math.min((r.width - 40) / ancho, (r.height - 50) / alto, 1.05);
      // Al abrir, se prioriza la legibilidad: escala mínima de 0.75 centrada en la raíz.
      if (inicial) k = Math.max(k, 0.75);
      k = Math.max(k, 0.12);
      this.vista.k = k;
      this.vista.x = ancho * k < r.width ? (r.width - ancho * k) / 2 : r.width / 2 - this.raiz._x * k;
      this.vista.y = 24;
      this._transformar();
    }

    _transformar() {
      const { x, y, k } = this.vista;
      this.g.setAttribute("transform", `translate(${x.toFixed(1)},${y.toFixed(1)}) scale(${k.toFixed(4)})`);
    }

    _medir(n) {
      const sub = n.tipo ? n.tipo : (n.detalle || "");
      const a = medir(n.etiqueta, "500 12px 'Fira Sans', sans-serif");
      const b = sub ? medir(sub, n.tipo ? "9.5px 'DejaVu Sans Mono', monospace" : "10.5px 'Fira Sans', sans-serif") : 0;
      n._w = Math.max(58, Math.min(260, Math.max(a, b) + 26));
    }

    _anchoSubarbol(n) {
      this._medir(n);
      const hijos = !n._contraido && n.hijos ? n.hijos : [];
      if (!hijos.length) { n._sw = n._w; return n._sw; }
      const suma = hijos.reduce((s, h) => s + this._anchoSubarbol(h), 0) + SEPARACION * (hijos.length - 1);
      n._sw = Math.max(n._w, suma);
      return n._sw;
    }

    _colocar(n, x0, prof) {
      n._y = prof * NIVEL;
      const hijos = !n._contraido && n.hijos ? n.hijos : [];
      if (!hijos.length) { n._x = x0 + n._sw / 2; return; }
      const total = hijos.reduce((s, h) => s + h._sw, 0) + SEPARACION * (hijos.length - 1);
      let x = x0 + (n._sw - total) / 2;
      hijos.forEach((h) => { this._colocar(h, x, prof + 1); x += h._sw + SEPARACION; });
      n._x = (hijos[0]._x + hijos[hijos.length - 1]._x) / 2;
    }

    dibujar() {
      this._anchoSubarbol(this.raiz);
      this._colocar(this.raiz, 0, 0);
      this.indice = new Map();
      const aristas = [];
      const nodos = [];
      let maxY = 0;
      const recorrer = (n) => {
        this.indice.set(n._id, n);
        maxY = Math.max(maxY, n._y);
        const cat = categoria(n);
        const color = COLORES[cat];
        const hijos = !n._contraido && n.hijos ? n.hijos : [];
        hijos.forEach((h) => {
          const x1 = n._x, y1 = n._y + ALTO_NODO, x2 = h._x, y2 = h._y;
          const ym = (y1 + y2) / 2;
          aristas.push(`<path class="arista" d="M${x1},${y1 + (n.hijos ? 7 : 0)} C${x1},${ym} ${x2},${ym} ${x2},${y2}"/>`);
          if (h.rol) aristas.push(`<text class="rol" x="${x2}" y="${y2 - 6}" text-anchor="middle">${U.esc(h.rol)}</text>`);
          recorrer(h);
        });
        const x = n._x - n._w / 2, y = n._y;
        const sub = n.tipo || n.detalle || "";
        const claseSub = n.tipo ? "tipo-nodo" : "detalle";
        const titulo = `${n.clase}${n.linea ? " · línea " + n.linea : ""}${n.tipo ? " · tipo " + n.tipo : ""}` +
          `${n.valor !== undefined ? " · valor constante " + n.valor : ""}`;
        let conmutar = "";
        if (n.hijos && n.hijos.length) {
          const cx = n._x, cy = y + ALTO_NODO + 1;
          conmutar = `<g class="conmutar" style="cursor:pointer"><circle cx="${cx}" cy="${cy}" r="7" fill="#fff" stroke="${color}" stroke-width="1.2"/>` +
            `<path d="M${cx - 3.5},${cy}h7${n._contraido ? `M${cx},${cy - 3.5}v7` : ""}" stroke="${color}" stroke-width="1.4"/>` +
            (n._contraido ? `<text x="${cx + 11}" y="${cy + 4}" class="rol">${U.numero(contarDescendientes(n))} nodos</text>` : "") + `</g>`;
        }
        nodos.push(`<g class="nodo${n._contraido ? " colapsado" : ""}${this.seleccionado === n._id ? " seleccionado" : ""}" data-id="${n._id}" style="--nc:${color};cursor:pointer">
          <title>${U.esc(titulo)}</title>
          <rect x="${x}" y="${y}" width="${n._w}" height="${ALTO_NODO}" rx="6"/>
          <rect class="franja" x="${x}" y="${y + 6}" width="3" height="${ALTO_NODO - 12}" rx="1.5"/>
          <text x="${n._x}" y="${y + (sub ? 17 : 24)}" text-anchor="middle" font-weight="500">${U.esc(recortar(n.etiqueta, 34))}</text>
          ${sub ? `<text class="${claseSub}" x="${n._x}" y="${y + 31}" text-anchor="middle">${U.esc(recortar(sub, 38))}</text>` : ""}
          ${conmutar}</g>`);
      };
      recorrer(this.raiz);
      this.limites = { ancho: this.raiz._sw, alto: maxY + ALTO_NODO + 30 };
      this.g.innerHTML = aristas.join("") + nodos.join("");
      this._transformar();
    }
  }

  function recortar(t, n) {
    t = String(t);
    return t.length > n ? t.slice(0, n - 1) + "…" : t;
  }

  function contarDescendientes(n) {
    return (n.hijos || []).reduce((s, h) => s + 1 + contarDescendientes(h), 0);
  }

  /** Vista de esquema: lista anidada plegable, útil para árboles muy grandes. */
  function esquema(raiz) {
    const linea = (n) => {
      const partes = [];
      if (n.rol) partes.push(`<span class="e-rol">${U.esc(n.rol)}:</span> `);
      partes.push(`<b style="color:${COLORES[categoria(n)]};font-weight:600">${U.esc(n.etiqueta)}</b>`);
      if (n.detalle) partes.push(` <span class="e-rol">${U.esc(n.detalle)}</span>`);
      if (n.tipo) partes.push(` <span class="e-tipo">: ${U.esc(n.tipo)}</span>`);
      if (n.valor !== undefined) partes.push(` <span class="e-rol">= ${U.esc(n.valor)}</span>`);
      if (n.linea) partes.push(` <span class="e-linea" data-linea="${n.linea}">l. ${n.linea}</span>`);
      return partes.join("");
    };
    const rec = (n, prof) => {
      if (!n.hijos || !n.hijos.length) return `<details><summary class="hoja">${linea(n)}</summary></details>`;
      return `<details${prof < 3 ? " open" : ""}><summary>${linea(n)}</summary>${n.hijos.map((h) => rec(h, prof + 1)).join("")}</details>`;
    };
    return rec(raiz, 0);
  }

  function leyenda() {
    return Object.entries(NOMBRES).map(([k, v]) => `<span><i style="--nc:${COLORES[k]}"></i>${v}</span>`).join("");
  }

  return { VisorArbol, esquema, leyenda };
})();
