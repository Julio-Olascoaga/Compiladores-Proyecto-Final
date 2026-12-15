/*
 * Editor de código con resaltado de sintaxis de C.
 * Un <textarea> transparente se superpone a un <pre> coloreado; ambos
 * comparten tipografía y desplazamiento, así el texto se edita con los
 * controles nativos del navegador y se ve resaltado.
 */
"use strict";

const Editor = (() => {
  const RESERVADAS = new Set(("auto break case const continue default do else enum extern for goto if inline " +
    "register restrict return sizeof static struct switch typedef union volatile while _Alignas _Alignof " +
    "_Atomic _Generic _Noreturn _Static_assert _Thread_local").split(" "));
  const TIPOS = new Set(("void char short int long float double signed unsigned _Bool _Complex bool size_t " +
    "FILE int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t").split(" "));
  const ALTO_LINEA = 21;
  const RELLENO = 12;

  const PATRONES = [
    ["comentario", /\/\/.*/y],
    ["bloque", /\/\*/y],
    ["cadena", /(?:u8|[LuU])?"(?:\\.|[^"\\])*"?/y],
    ["cadena", /(?:[LuU])?'(?:\\.|[^'\\])*'?/y],
    ["numero", /(?:0[xX][0-9a-fA-F]+|0[bB][01]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)[uUlLfF]*\w*/y],
    ["palabra", /[A-Za-z_\u00C0-\u024F][\w\u00C0-\u024F]*/y],
    ["operador", /[+\-*/%=<>!&|^~?:.]+/y],
    ["espacio", /\s+/y],
    ["otro", /[\s\S]/y],
  ];

  function segmentarLinea(linea, enComentario) {
    const segs = [];
    let i = 0;
    if (enComentario) {
      const fin = linea.indexOf("*/");
      if (fin < 0) return { segs: [{ t: linea, c: "comentario", i: 0 }], enComentario: true };
      segs.push({ t: linea.slice(0, fin + 2), c: "comentario", i: 0 });
      i = fin + 2;
      enComentario = false;
    }
    if (i === 0 && /^\s*#/.test(linea)) {
      let fin = linea.length;
      const c1 = linea.indexOf("//"), c2 = linea.indexOf("/*");
      [c1, c2].forEach((c) => { if (c >= 0 && c < fin) fin = c; });
      segs.push({ t: linea.slice(0, fin), c: "directiva", i: 0 });
      i = fin;
    }
    while (i < linea.length) {
      for (const [clase, re] of PATRONES) {
        re.lastIndex = i;
        const m = re.exec(linea);
        if (!m || !m[0]) continue;
        if (clase === "bloque") {
          const fin = linea.indexOf("*/", i + 2);
          if (fin < 0) {
            segs.push({ t: linea.slice(i), c: "comentario", i });
            return { segs, enComentario: true };
          }
          segs.push({ t: linea.slice(i, fin + 2), c: "comentario", i });
          i = fin + 2;
          break;
        }
        let c = clase;
        if (clase === "palabra") c = RESERVADAS.has(m[0]) ? "reservada" : TIPOS.has(m[0]) ? "tipo" : "";
        if (clase === "espacio" || clase === "otro") c = "";
        segs.push({ t: m[0], c, i });
        i += m[0].length;
        break;
      }
    }
    return { segs, enComentario };
  }

  class EditorCodigo {
    constructor(contenedor, opciones = {}) {
      this.opciones = opciones;
      this.diagnosticos = [];
      this.excluidas = new Set();
      contenedor.innerHTML = `
        <div class="editor-gutter" aria-hidden="true"></div>
        <div class="editor-cuerpo">
          <div class="linea-resaltada" hidden></div>
          <pre aria-hidden="true"></pre>
          <textarea spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off"
            aria-label="Código fuente en C" placeholder="Escriba o pegue un programa en C, o abra un archivo .c"></textarea>
        </div>`;
      this.contenedor = contenedor;
      this.gutter = contenedor.querySelector(".editor-gutter");
      this.pre = contenedor.querySelector("pre");
      this.area = contenedor.querySelector("textarea");
      this.marcaLinea = contenedor.querySelector(".linea-resaltada");
      this.lineaMarcada = 0;
      this._enlazar();
    }

    get valor() { return this.area.value; }
    set valor(texto) {
      this.area.value = texto.replace(/\r\n?/g, "\n");
      this.area.scrollTop = 0;
      this.area.setSelectionRange(0, 0);
      this.diagnosticos = [];
      this.excluidas = new Set();
      this.marcarLinea(0);
      this.pintar();
    }

    _enlazar() {
      const a = this.area;
      a.addEventListener("input", () => {
        this.pintar();
        this.opciones.alCambiar?.(a.value);
      });
      a.addEventListener("scroll", () => this._sincronizar());
      a.addEventListener("keydown", (e) => this._teclas(e));
      a.addEventListener("click", () => this._lineaActual());
      a.addEventListener("keyup", () => this._lineaActual());
      this.gutter.addEventListener("click", (e) => {
        const fila = e.target.closest("div[data-n]");
        if (fila) this.irALinea(Number(fila.dataset.n), 1);
      });
      // Arrastrar y soltar archivos
      ["dragenter", "dragover"].forEach((ev) => this.contenedor.addEventListener(ev, (e) => {
        e.preventDefault(); this.contenedor.classList.add("arrastrando");
      }));
      ["dragleave", "drop"].forEach((ev) => this.contenedor.addEventListener(ev, (e) => {
        e.preventDefault(); this.contenedor.classList.remove("arrastrando");
      }));
      this.contenedor.addEventListener("drop", (e) => {
        const archivo = e.dataTransfer?.files?.[0];
        if (archivo) this.opciones.alSoltar?.(archivo);
      });
    }

    _teclas(e) {
      const a = this.area;
      if (e.key === "Tab" && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        const ini = a.selectionStart, fin = a.selectionEnd;
        if (ini === fin && !e.shiftKey) {
          this._insertar("    ");
          return;
        }
        // Sangrar o quitar sangría a varias líneas seleccionadas
        const texto = a.value;
        const inicioLinea = texto.lastIndexOf("\n", ini - 1) + 1;
        const bloque = texto.slice(inicioLinea, fin);
        const nuevo = e.shiftKey
          ? bloque.replace(/^ {1,4}/gm, "")
          : bloque.replace(/^/gm, "    ");
        a.setSelectionRange(inicioLinea, fin);
        document.execCommand("insertText", false, nuevo);
        a.setSelectionRange(inicioLinea, inicioLinea + nuevo.length);
        return;
      }
      if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
        const texto = a.value;
        const ini = a.selectionStart;
        const inicioLinea = texto.lastIndexOf("\n", ini - 1) + 1;
        const linea = texto.slice(inicioLinea, ini);
        let sangria = (linea.match(/^\s*/) || [""])[0];
        if (/\{\s*$/.test(linea)) sangria += "    ";
        e.preventDefault();
        this._insertar("\n" + sangria);
        return;
      }
      if (e.key === "}" && !e.ctrlKey) {
        const texto = a.value;
        const ini = a.selectionStart;
        const inicioLinea = texto.lastIndexOf("\n", ini - 1) + 1;
        const antes = texto.slice(inicioLinea, ini);
        if (/^\s{4,}$/.test(antes) && a.selectionStart === a.selectionEnd) {
          e.preventDefault();
          a.setSelectionRange(ini - 4, ini);
          this._insertar("}");
        }
      }
    }

    _insertar(texto) {
      // execCommand conserva la pila de deshacer del navegador
      if (!document.execCommand("insertText", false, texto)) {
        const a = this.area;
        const ini = a.selectionStart;
        a.setRangeText(texto, ini, a.selectionEnd, "end");
        a.dispatchEvent(new Event("input"));
      }
    }

    _sincronizar() {
      this.pre.scrollTop = this.area.scrollTop;
      this.pre.scrollLeft = this.area.scrollLeft;
      this.gutter.scrollTop = this.area.scrollTop;
      this._posicionarMarca();
    }

    _lineaActual() {
      const n = this.area.value.slice(0, this.area.selectionStart).split("\n").length;
      if (n === this._actual) return;
      this._actual = n;
      U.$$(".actual", this.gutter).forEach((d) => d.classList.remove("actual"));
      this.gutter.children[n - 1]?.classList.add("actual");
    }

    setDiagnosticos(lista, excluidas = []) {
      this.diagnosticos = lista || [];
      this.excluidas = new Set(excluidas);
      this.pintar();
    }

    pintar() {
      const lineas = this.area.value.split("\n");
      const porLinea = new Map();
      for (const d of this.diagnosticos) {
        if (!porLinea.has(d.linea)) porLinea.set(d.linea, []);
        porLinea.get(d.linea).push(d);
      }
      let enComentario = false;
      const htmlLineas = [];
      const gutter = [];
      lineas.forEach((linea, k) => {
        const n = k + 1;
        const r = segmentarLinea(linea, enComentario);
        enComentario = r.enComentario;
        const diags = porLinea.get(n) || [];
        const marcas = new Map();
        for (const d of diags) {
          if (d.severidad === "nota") continue;
          let idx = r.segs.findIndex((s) => d.columna - 1 >= s.i && d.columna - 1 < s.i + s.t.length);
          if (idx < 0 || !r.segs[idx].t.trim()) {
            // Columna al final del token anterior (p. ej. «falta ;»): se marca el token previo.
            for (let j = (idx < 0 ? r.segs.length : idx) - 1; j >= 0; j--) {
              if (r.segs[j].t.trim()) { idx = j; break; }
            }
          }
          if (idx >= 0) {
            const previa = marcas.get(idx);
            if (previa !== "error") marcas.set(idx, d.severidad);
          }
        }
        let h = r.segs.map((s, idx) => {
          const clases = [];
          if (s.c) clases.push("sx-" + s.c);
          if (marcas.has(idx)) clases.push("sx-" + marcas.get(idx));
          const t = U.esc(s.t);
          return clases.length ? `<span class="${clases.join(" ")}">${t}</span>` : t;
        }).join("");
        if (this.excluidas.has(n)) h = `<span class="sx-excluido">${h}</span>`;
        htmlLineas.push(h);
        const sev = diags.some((d) => d.severidad === "error") ? "m-error"
          : diags.some((d) => d.severidad === "advertencia") ? "m-advertencia"
          : diags.length ? "m-nota" : "";
        const clases = [sev, this.excluidas.has(n) ? "excluida" : "", n === this._actual ? "actual" : ""]
          .filter(Boolean).join(" ");
        gutter.push(`<div data-n="${n}"${clases ? ` class="${clases}"` : ""}>${n}</div>`);
      });
      this.pre.innerHTML = htmlLineas.join("\n") + "\n ";
      this.gutter.innerHTML = gutter.join("") + `<div style="height:${RELLENO * 2}px"></div>`;
      this._sincronizar();
    }

    irALinea(n, columna = 1) {
      const lineas = this.area.value.split("\n");
      n = Math.max(1, Math.min(n, lineas.length));
      let pos = 0;
      for (let i = 0; i < n - 1; i++) pos += lineas[i].length + 1;
      pos += Math.max(0, Math.min(columna - 1, lineas[n - 1].length));
      const a = this.area;
      a.focus({ preventScroll: true });
      a.setSelectionRange(pos, pos);
      const objetivo = (n - 1) * ALTO_LINEA - a.clientHeight / 3;
      a.scrollTop = Math.max(0, objetivo);
      this.marcarLinea(n);
      this._lineaActual();
    }

    marcarLinea(n) {
      this.lineaMarcada = n;
      this.marcaLinea.hidden = !n;
      this._posicionarMarca();
    }

    _posicionarMarca() {
      if (!this.lineaMarcada) return;
      this.marcaLinea.style.top = `${RELLENO + (this.lineaMarcada - 1) * ALTO_LINEA - this.area.scrollTop}px`;
    }

    enfocar() { this.area.focus(); }
  }

  return { EditorCodigo, segmentarLinea };
})();
