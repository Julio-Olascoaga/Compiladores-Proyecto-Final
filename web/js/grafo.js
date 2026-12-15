/*
 * Grafo de flujo de control (bloques básicos) en SVG.
 * Los bloques se apilan en el orden del código. La caída a la instrucción
 * siguiente se dibuja como flecha vertical; los saltos hacia adelante, a la
 * derecha; los saltos hacia atrás (ciclos), a la izquierda y punteados.
 */
"use strict";

const Grafo = (() => {
  const ALTO_LINEA = 16;
  const CABECERA = 24;
  const SEP = 34;
  const CARRIL = 11;

  const lienzo = document.createElement("canvas").getContext("2d");
  function ancho(texto) {
    lienzo.font = "11.5px 'DejaVu Sans Mono', monospace";
    return lienzo.measureText(texto).width;
  }

  function dibujar(bloques) {
    if (!bloques || !bloques.length) return `<p class="vacio">La función no tiene instrucciones.</p>`;
    const indice = new Map(bloques.map((b, i) => [b.id, i]));
    const anchoCaja = Math.min(520, Math.max(170, ...bloques.flatMap((b) =>
      [ancho(b.etiquetas.join(", ")) + 70, ...b.instrucciones.map((t) => ancho(t) + 30)])));
    const alturas = bloques.map((b) => CABECERA + Math.max(1, b.instrucciones.length) * ALTO_LINEA + 10);

    // Aristas que no son caída directa: se asignan carriles para que no se encimen
    const saltos = [];
    bloques.forEach((b, i) => {
      b.sucesores.forEach((s) => {
        const j = indice.get(s);
        if (j === undefined) return;
        if (j === i + 1 && (b.sucesores.length === 1 || s === b.sucesores[b.sucesores.length - 1])) return;
        saltos.push({ i, j, atras: j <= i });
      });
    });
    const carriles = { izq: [], der: [] };
    saltos.sort((a, b) => Math.abs(a.j - a.i) - Math.abs(b.j - b.i));
    saltos.forEach((s) => {
      const lado = s.atras ? carriles.izq : carriles.der;
      const lo = Math.min(s.i, s.j), hi = Math.max(s.i, s.j);
      let carril = 0;
      while (lado[carril] && lado[carril].some(([a, b]) => !(hi < a || lo > b))) carril++;
      (lado[carril] = lado[carril] || []).push([lo, hi]);
      s.carril = carril;
    });
    const margenIzq = 30 + carriles.izq.length * CARRIL;
    const margenDer = 30 + carriles.der.length * CARRIL;
    const ys = [];
    let y = 30;
    alturas.forEach((h) => { ys.push(y); y += h + SEP; });
    const anchoTotal = margenIzq + anchoCaja + margenDer;
    const altoTotal = y;
    const x0 = margenIzq;
    const partes = [];

    partes.push(`<defs>
      <marker id="punta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9z" fill="#8E95B0"/></marker>
      <marker id="punta-atras" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9z" fill="#E0532F"/></marker>
    </defs>`);
    partes.push(`<text x="${x0 + anchoCaja / 2}" y="12" text-anchor="middle" class="rol">entrada</text>`);
    partes.push(`<path class="cfg-arista" d="M${x0 + anchoCaja / 2},16 V${ys[0] - 2}" marker-end="url(#punta)"/>`);

    bloques.forEach((b, i) => {
      // Caída directa
      if (b.sucesores.some((s) => indice.get(s) === i + 1)) {
        const yb = ys[i] + alturas[i];
        partes.push(`<path class="cfg-arista" d="M${x0 + anchoCaja / 2},${yb} V${ys[i + 1] - 2}" marker-end="url(#punta)"/>`);
      }
    });
    saltos.forEach((s) => {
      const yOrigen = ys[s.i] + alturas[s.i] - 12;
      const yDestino = ys[s.j] + 12;
      if (s.atras) {
        const xc = x0 - 16 - s.carril * CARRIL;
        partes.push(`<path class="cfg-arista atras" d="M${x0},${yOrigen} H${xc} V${yDestino} H${x0 - 2}" marker-end="url(#punta-atras)"/>`);
      } else {
        const xd = x0 + anchoCaja;
        const xc = xd + 16 + s.carril * CARRIL;
        partes.push(`<path class="cfg-arista" d="M${xd},${yOrigen} H${xc} V${yDestino} H${xd + 2}" marker-end="url(#punta)"/>`);
      }
    });

    bloques.forEach((b, i) => {
      const yb = ys[i];
      const h = alturas[i];
      const lineas = b.instrucciones.length ? b.instrucciones : ["(vacío)"];
      partes.push(`<g class="bloque">
        <rect class="caja" x="${x0}" y="${yb}" width="${anchoCaja}" height="${h}" rx="5"/>
        <rect class="cinta" x="${x0}" y="${yb}" width="4" height="${h}" rx="2"/>
        <text class="b-id" x="${x0 + 12}" y="${yb + 16}">${U.esc(b.id)}</text>
        <text class="b-etq" x="${x0 + 42}" y="${yb + 16}">${U.esc(b.etiquetas.join(", "))}${b.salida ? (b.etiquetas.length ? " · " : "") + "salida" : ""}</text>
        ${lineas.map((t, k) => `<text x="${x0 + 12}" y="${yb + CABECERA + 12 + k * ALTO_LINEA}">${U.esc(t)}</text>`).join("")}
      </g>`);
    });
    return `<svg width="${anchoTotal}" height="${altoTotal}" viewBox="0 0 ${anchoTotal} ${altoTotal}" xmlns="http://www.w3.org/2000/svg">${partes.join("")}</svg>`;
  }

  return { dibujar };
})();
