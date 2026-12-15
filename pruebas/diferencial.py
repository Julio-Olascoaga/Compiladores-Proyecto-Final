"""
Prueba diferencial: compara la salida de un programa C compilado con gcc
contra la ejecución de su código intermedio (original y optimizado) en la
máquina virtual de Prisma.

Uso:  python pruebas/diferencial.py [archivo.c …]
Sin argumentos usa los ejemplos válidos y los casos de pruebas/casos/.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from compilador.diagnosticos import ColectorDiagnosticos  # noqa: E402
from compilador.lexico import analizar_lexico  # noqa: E402
from compilador.preprocesador import preprocesar  # noqa: E402
from compilador.sintactico import analizar_sintaxis  # noqa: E402
from compilador.semantico import analizar_semantica  # noqa: E402
from compilador.intermedio import generar_codigo  # noqa: E402
from compilador.optimizador import optimizar_programa  # noqa: E402
from compilador.maquina import ejecutar  # noqa: E402

ENTRADAS = {
    "09_calculadora_menu.c": "1 8 5\n4 9 0\n4 9 3\n7\n3 6 7\n0\n",
    "c17_entrada_alumnos.c": "Compiladores 4 8.5 9 7.25 10\n",
    "c22_estilo_visual_studio.c": "Ana 5\n",
}


def compilar_y_ejecutar(ruta: str, entrada: str) -> str | None:
    if shutil.which("gcc") is None:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "prog")
        r = subprocess.run(["gcc", "-std=c11", "-w", "-o", exe, ruta, "-lm"], capture_output=True, text=True)
        if r.returncode != 0:
            return None
        r = subprocess.run([exe], input=entrada, capture_output=True, text=True, timeout=20)
        return r.stdout


def prisma(ruta: str, entrada: str) -> tuple[dict, dict, list]:
    with open(ruta, encoding="utf-8") as f:
        fuente = f.read()
    diag = ColectorDiagnosticos()
    toks, _ = analizar_lexico(fuente, diag)
    toks, pp = preprocesar(toks, diag)
    prog = analizar_sintaxis(toks, diag)
    sem = analizar_semantica(prog, diag, pp.encabezados)
    errores = [d for d in diag.lista if d.severidad == "error"]
    if errores:
        return {}, {}, errores
    funciones, globales = generar_codigo(prog, sem)
    optimizadas, _ = optimizar_programa(funciones)
    a = ejecutar(funciones, globales, entrada)
    b = ejecutar(optimizadas, globales, entrada)
    return a, b, []


def casos_por_defecto() -> list[str]:
    rutas = []
    for carpeta in ("ejemplos", os.path.join("pruebas", "casos")):
        d = os.path.join(RAIZ, carpeta)
        for nombre in sorted(os.listdir(d)):
            if nombre.endswith(".c") and "error" not in nombre:
                rutas.append(os.path.join(d, nombre))
    return rutas


def main(rutas: list[str]) -> int:
    fallos = 0
    for ruta in rutas:
        nombre = os.path.basename(ruta)
        entrada = ENTRADAS.get(nombre, "")
        esperado = compilar_y_ejecutar(ruta, entrada)
        a, b, errores = prisma(ruta, entrada)
        if errores:
            print(f"✗ {nombre}: Prisma reporta errores: {errores[0].mensaje} (l. {errores[0].linea})")
            fallos += 1
            continue
        estado = []
        ok = True
        for etiqueta, r in (("original", a), ("optimizado", b)):
            if r.get("error"):
                estado.append(f"{etiqueta}: {r['error']}")
                ok = False
            elif esperado is not None and r["salida"] != esperado:
                estado.append(f"{etiqueta}: salida distinta")
                ok = False
        if ok:
            reduccion = 100 * (a["pasos"] - b["pasos"]) / a["pasos"] if a["pasos"] else 0
            print(f"✓ {nombre:34} {a['pasos']:>9,} → {b['pasos']:>9,} instrucciones ejecutadas "
                  f"(−{reduccion:.1f} %)")
        else:
            fallos += 1
            print(f"✗ {nombre}: {'; '.join(estado)}")
            if esperado is not None:
                for etiqueta, r in (("gcc", {"salida": esperado}), ("original", a), ("optimizado", b)):
                    print(f"   --- {etiqueta} ---")
                    print("   " + r.get("salida", "")[:600].replace("\n", "\n   "))
    print(f"\n{len(rutas) - fallos} de {len(rutas)} programas coinciden con gcc.")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or casos_por_defecto()))
