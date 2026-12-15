#!/usr/bin/env python3
"""
Prisma · Analizador de código C — punto de entrada.

    python prisma.py                      inicia la interfaz gráfica en el navegador
    python prisma.py --puerto 9000        usa otro puerto
    python prisma.py --sin-navegador      no abre el navegador automáticamente
    python prisma.py programa.c           análisis en la terminal (sin interfaz)
    python prisma.py programa.c --tokens --tac --optimizado --entrada "5 3"

Requiere Python 3.10 o posterior. No necesita bibliotecas externas.
"""
from __future__ import annotations

import argparse
import os
import sys

if sys.version_info < (3, 10):
    sys.exit("Prisma requiere Python 3.10 o posterior.")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Las consolas antiguas de Windows no usan UTF-8: se evita que «✓» o «ñ» detengan el programa.
for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

COLORES = sys.stdout.isatty() and os.name != "nt" or os.environ.get("FORCE_COLOR")
SEVERIDAD = {"error": ("\033[31m", "error"), "advertencia": ("\033[33m", "advertencia"),
             "nota": ("\033[36m", "nota")}


def color(texto: str, codigo: str) -> str:
    return f"{codigo}{texto}\033[0m" if COLORES else texto


def reporte_terminal(ruta: str, args) -> int:
    from compilador.pipeline import analizar
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            fuente = f.read()
    except OSError as e:
        print(f"No se pudo abrir «{ruta}»: {e}")
        return 2
    r = analizar(fuente, args.entrada or "", ejecutar_programa=not args.sin_ejecutar)
    print(color(f"\nPrisma · {os.path.basename(ruta)}", "\033[1m"))
    print(f"{r['resumen']['lineas']} líneas · {r['resumen']['tiempo_ms']} ms\n")
    for fase in r["fases"]:
        marca = {"ok": "✓", "advertencias": "!", "errores": "✗", "omitida": "–", "fallo": "✗"}[fase["estado"]]
        print(f"  {marca} {fase['nombre']:<22} {fase['metrica']:<20} "
              f"{fase['errores']} errores, {fase['advertencias']} advertencias")
    if r["diagnosticos"]:
        print()
        for d in r["diagnosticos"]:
            codigo, nombre = SEVERIDAD.get(d["severidad"], ("", d["severidad"]))
            print(f"  {ruta}:{d['linea']}:{d['columna']}: {color(nombre, codigo)} [{d['fase']}] {d['mensaje']}")
            if d["sugerencia"]:
                print(f"      {d['sugerencia']}")
    if args.tokens and "lexico" in r:
        print("\nTokens")
        for t in r["lexico"]["tokens"]:
            print(f"  {t['n']:>4}  {t['linea']:>3}:{t['columna']:<3} {t['categoria']:<26} {t['lexema']}")
    if args.tac and r.get("intermedio", {}).get("disponible"):
        print("\nCódigo de tres direcciones")
        for f in r["intermedio"]["funciones"]:
            for q in f["instrucciones"]:
                sangria = "" if q["op"] in ("etiqueta", "func", "endfunc") else "    "
                print(f"  {sangria}{q['texto']}")
    if args.optimizado and r.get("optimizacion", {}).get("disponible"):
        o = r["optimizacion"]
        print(f"\nCódigo optimizado ({o['antes']} → {o['despues']} instrucciones, −{o['reduccion']} %)")
        for f in o["funciones"]:
            for q in f["instrucciones"]:
                sangria = "" if q["op"] in ("etiqueta", "func", "endfunc") else "    "
                print(f"  {sangria}{q['texto']}")
    ej = r.get("ejecucion")
    if ej and "original" in ej:
        print("\nSalida del programa (máquina virtual)")
        print("  " + ej["original"]["salida"].replace("\n", "\n  "))
        if ej["original"]["error"]:
            print(color(f"  {ej['original']['error']}", "\033[31m"))
    return 0 if r["ok"] else 1


def main() -> int:
    p = argparse.ArgumentParser(description="Prisma · Analizador de código C")
    p.add_argument("archivo", nargs="?", help="programa .c para analizar en la terminal")
    p.add_argument("--puerto", type=int, default=8765, help="puerto del servidor (8765)")
    p.add_argument("--sin-navegador", action="store_true", help="no abrir el navegador")
    p.add_argument("--publico", action="store_true",
                   help="aceptar conexiones de otros equipos de la red (0.0.0.0)")
    p.add_argument("--tokens", action="store_true", help="mostrar la tabla de tokens")
    p.add_argument("--tac", action="store_true", help="mostrar el código de tres direcciones")
    p.add_argument("--optimizado", action="store_true", help="mostrar el código optimizado")
    p.add_argument("--entrada", help="texto para la entrada estándar del programa")
    p.add_argument("--sin-ejecutar", action="store_true", help="no ejecutar el programa")
    args = p.parse_args()
    if args.archivo:
        return reporte_terminal(args.archivo, args)
    from servidor import iniciar
    iniciar(args.puerto, not args.sin_navegador, "0.0.0.0" if args.publico else "127.0.0.1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
