"""
Orquestación de las fases del compilador.

Ejecuta, en orden, las fases de análisis y síntesis sobre un texto fuente y
reúne sus resultados en una sola estructura serializable a JSON que consume la
interfaz gráfica (o la línea de comandos).

Cada fase se ejecuta aislada: si una fase falla internamente, el error se
reporta como diagnóstico y las fases posteriores se omiten, pero la
herramienta nunca deja de responder.
"""
from __future__ import annotations

import sys
import time
import traceback
from collections import Counter, OrderedDict

from . import __version__
from .arbol import a_dict, contar_nodos, profundidad, Nodo
from .diagnosticos import ColectorDiagnosticos, ERROR, ADVERTENCIA, NOTA
from .intermedio import generar_codigo
from .lexico import analizar_lexico
from .maquina import ejecutar
from .optimizador import optimizar_programa, describir_bloques
from .preprocesador import preprocesar
from .semantico import analizar_semantica
from .sintactico import analizar_sintaxis
from .tipos import tamano_de
from .tokens import Cat

TAMANO_MAXIMO = 400_000   # caracteres

FASES = OrderedDict([
    ("lexico", "Análisis léxico"),
    ("sintactico", "Análisis sintáctico"),
    ("semantico", "Análisis semántico"),
    ("intermedio", "Código intermedio"),
    ("optimizacion", "Optimización"),
])

FASE_DIAGNOSTICO = {
    "lexico": ("léxica", "preprocesador"),
    "sintactico": ("sintáctica",),
    "semantico": ("semántica",),
    "intermedio": ("código intermedio",),
    "optimizacion": ("optimización",),
}

SENTENCIAS = {"If", "While", "DoWhile", "For", "Switch", "Case", "Default", "Break", "Continue",
              "Return", "Goto", "Etiqueta", "SentenciaExpresion", "Vacia", "Bloque", "Declaracion"}


def _contar(n: Nodo, clases: set[str]) -> int:
    if n.archivo:
        return 0
    return (1 if n.clase in clases else 0) + sum(_contar(h, clases) for h in n.hijos())


LIMITE_PASOS = 1_500_000


def analizar(fuente: str, entrada: str = "", ejecutar_programa: bool = True) -> dict:
    """Ejecuta todas las fases y devuelve el resultado completo.

    entrada            texto que recibe el programa por la entrada estándar (scanf, getchar…)
    ejecutar_programa  si es verdadero, el código intermedio original y el optimizado se
                       ejecutan en la máquina virtual para comprobar que producen la misma salida
    """
    if sys.getrecursionlimit() < 20000:
        sys.setrecursionlimit(20000)
    inicio_total = time.perf_counter()
    diag = ColectorDiagnosticos()
    tiempos: dict[str, float] = {}
    resultado: dict = {"version": __version__, "fases": {}}
    estado_fase: dict[str, str] = {}

    if len(fuente) > TAMANO_MAXIMO:
        diag.error("léxica", f"El archivo es demasiado grande ({len(fuente):,} caracteres); "
                   f"el máximo es {TAMANO_MAXIMO:,}", 1, 1)
        fuente = fuente[:TAMANO_MAXIMO]

    def fase(clave: str, funcion):
        t0 = time.perf_counter()
        try:
            valor = funcion()
            estado_fase[clave] = "ok"
            return valor
        except RecursionError:
            diag.error(FASE_DIAGNOSTICO[clave][0], "El programa tiene un anidamiento demasiado profundo "
                       "para analizarlo", 1, 1)
            estado_fase[clave] = "fallo"
        except Exception as exc:  # la herramienta nunca debe caerse
            traceback.print_exc()
            diag.error(FASE_DIAGNOSTICO[clave][0],
                       f"Error interno del analizador en la fase de {FASES[clave].lower()}: "
                       f"{type(exc).__name__}: {exc}", 1, 1,
                       "Este es un defecto de la herramienta, no de su programa.")
            estado_fase[clave] = "fallo"
        finally:
            tiempos[clave] = round((time.perf_counter() - t0) * 1000, 2)
        return None

    # ---------------------------------------------------------------- 1. léxico + preprocesador
    def f_lexico():
        tokens, stats = analizar_lexico(fuente, diag)
        expandidos, pp = preprocesar(tokens, diag)
        return tokens, stats, expandidos, pp

    lex = fase("lexico", f_lexico)
    if lex is None:
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)
    tokens, stats, expandidos, pp = lex
    usuario = [t for t in tokens if t.cat != Cat.FIN]
    conteo = Counter(t.cat for t in usuario)
    identificadores: dict[str, list[int]] = {}
    for t in usuario:
        if t.cat == Cat.IDENTIFICADOR:
            identificadores.setdefault(t.lexema, []).append(t.linea)
    macros = [{"nombre": m.nombre, "firma": m.firma(), "cuerpo": m.texto_cuerpo, "linea": m.linea,
               "usos": pp.usos_macros.get(m.nombre, 0)}
              for m in pp.macros.values() if not m.archivo]
    resultado["lexico"] = {
        "tokens": [t.a_dict(i + 1) for i, t in enumerate(usuario)],
        "conteo": dict(conteo.most_common()),
        "identificadores": [{"nombre": k, "apariciones": len(v), "lineas": sorted(set(v))}
                            for k, v in sorted(identificadores.items())],
        "comentarios": stats["comentarios"],
        "lineas": stats["lineas"],
        "macros": macros,
        "encabezados": pp.encabezados,
        "lineas_excluidas": sorted(pp.lineas_excluidas),
        "tokens_tras_preprocesar": sum(1 for t in expandidos if not t.archivo and t.cat != Cat.FIN),
    }

    # ---------------------------------------------------------------- 2. sintáctico
    programa = fase("sintactico", lambda: analizar_sintaxis(expandidos, diag))
    if programa is None:
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)
    usuario_decl = [d for d in programa.declaraciones if not d.archivo]
    resultado["sintactico"] = {
        "nodos": contar_nodos(programa),
        "profundidad": profundidad(programa),
        "funciones": sum(1 for d in usuario_decl if d.clase == "Funcion"),
        "declaraciones_globales": sum(1 for d in usuario_decl if d.clase == "Declaracion"),
        "sentencias": _contar(programa, SENTENCIAS),
    }

    # ---------------------------------------------------------------- 3. semántico
    errores_previos = diag.cuenta(severidad=ERROR)
    sem = fase("semantico", lambda: analizar_semantica(programa, diag, pp.encabezados,
                                                      parcial=errores_previos > 0))
    # El árbol se serializa después del análisis semántico para incluir los tipos.
    resultado["sintactico"]["arbol"] = a_dict(programa)
    if sem is None:
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)
    resultado["semantico"] = _resumen_semantico(sem, parcial=errores_previos > 0)

    # ---------------------------------------------------------------- 4. código intermedio
    errores = diag.cuenta(severidad=ERROR)
    if errores:
        motivo = (f"La generación de código se omite porque el programa tiene {errores} "
                  f"error{'es' if errores != 1 else ''}. Corríjalos para continuar.")
        resultado["intermedio"] = {"disponible": False, "motivo": motivo}
        resultado["optimizacion"] = {"disponible": False, "motivo": motivo}
        estado_fase["intermedio"] = estado_fase["optimizacion"] = "omitida"
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)

    generado = fase("intermedio", lambda: generar_codigo(programa, sem))
    if generado is None:
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)
    funciones, globales = generado
    total = sum(_instrucciones_reales(f.instrucciones) for f in funciones)
    resultado["intermedio"] = {
        "disponible": True,
        "funciones": [{
            "nombre": f.nombre,
            "linea": f.linea,
            "instrucciones": [q.a_dict() for q in f.instrucciones],
            "bloques": describir_bloques(f.instrucciones),
            "temporales": len({q.res for q in f.instrucciones if q.res in f.temporales}),
        } for f in funciones],
        "total": total,
        "temporales": sum(len({q.res for q in f.instrucciones if q.res in f.temporales}) for f in funciones),
    }

    # ---------------------------------------------------------------- 5. optimización
    opt = fase("optimizacion", lambda: optimizar_programa(funciones))
    if opt is None:
        return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)
    optimizadas, registro = opt
    despues = sum(_instrucciones_reales(f.instrucciones) for f in optimizadas)
    por_tecnica = Counter(r["tecnica"] for r in registro)
    resultado["optimizacion"] = {
        "disponible": True,
        "funciones": [{
            "nombre": f.nombre,
            "instrucciones": [q.a_dict() for q in f.instrucciones],
            "bloques": describir_bloques(f.instrucciones),
            "antes": _instrucciones_reales(o.instrucciones),
            "despues": _instrucciones_reales(f.instrucciones),
        } for f, o in zip(optimizadas, funciones)],
        "registro": registro,
        "por_tecnica": dict(por_tecnica.most_common()),
        "antes": total,
        "despues": despues,
        "reduccion": round(100 * (total - despues) / total, 1) if total else 0.0,
    }

    # ---------------------------------------------------------------- verificación por ejecución
    if ejecutar_programa and any(f.nombre == "main" for f in funciones):
        t0 = time.perf_counter()
        try:
            original = ejecutar(funciones, globales, entrada, LIMITE_PASOS)
            optimizado = ejecutar(optimizadas, globales, entrada, LIMITE_PASOS)
            resultado["ejecucion"] = {
                "original": original,
                "optimizado": optimizado,
                "coinciden": (original["salida"] == optimizado["salida"]
                              and original["codigo"] == optimizado["codigo"]
                              and original["error"] == optimizado["error"]),
                "entrada": entrada,
            }
        except Exception as exc:  # la verificación es opcional; nunca debe tumbar el análisis
            traceback.print_exc()
            resultado["ejecucion"] = {"error_interno": f"{type(exc).__name__}: {exc}"}
        tiempos["ejecucion"] = round((time.perf_counter() - t0) * 1000, 2)
    return _cerrar(resultado, diag, tiempos, estado_fase, fuente, inicio_total)


def _instrucciones_reales(instrucciones) -> int:
    return sum(1 for q in instrucciones if q.op not in ("label", "func", "endfunc"))


def _resumen_semantico(sem, parcial: bool) -> dict:
    simbolos = [s.a_dict() for s in sem.tabla.todos]
    ambitos = []
    for a in sem.tabla.ambitos:
        propios = [s for s in a.simbolos.values() if not s.archivo]
        if a.nivel > 0 or propios:
            ambitos.append({"nombre": a.nombre, "nivel": a.nivel, "linea": a.linea,
                            "padre": a.padre.nombre if a.padre else None,
                            "simbolos": len(propios)})
    estructuras = []
    for t in sem.estructuras:
        estructuras.append({
            "nombre": str(t),
            "tamano": t.tamano_bytes,
            "alineacion": t.alineacion,
            "linea": t.linea,
            "campos": [{"nombre": c.nombre or "(anónimo)", "tipo": str(c.tipo),
                        "desplazamiento": c.desplazamiento, "tamano": tamano_de(c.tipo)}
                       for c in (t.campos or [])],
        })
    funciones = []
    for s in sem.funciones:
        if s.archivo:
            continue
        funciones.append({"nombre": s.nombre, "firma": s.tipo.declarar(s.nombre), "linea": s.linea,
                          "definida": s.definido, "llamadas": len(s.lecturas)})
    return {"simbolos": simbolos, "ambitos": ambitos, "estructuras": estructuras,
            "funciones": funciones, "parcial": parcial}


def _cerrar(resultado: dict, diag: ColectorDiagnosticos, tiempos: dict, estado_fase: dict,
            fuente: str, inicio: float) -> dict:
    fases = []
    for clave, nombre in FASES.items():
        nombres = FASE_DIAGNOSTICO[clave]
        errores = sum(diag.cuenta(f, ERROR) for f in nombres)
        avisos = sum(diag.cuenta(f, ADVERTENCIA) for f in nombres)
        estado = estado_fase.get(clave, "omitida")
        if estado == "ok":
            estado = "errores" if errores else ("advertencias" if avisos else "ok")
        fases.append({"clave": clave, "nombre": nombre, "estado": estado, "errores": errores,
                      "advertencias": avisos, "tiempo_ms": tiempos.get(clave, 0.0),
                      "metrica": _metrica(clave, resultado)})
    resultado["fases"] = fases
    resultado["tiempos"] = tiempos
    resultado["diagnosticos"] = [d.a_dict() for d in diag.ordenados()]
    resultado["resumen"] = {
        "errores": diag.cuenta(severidad=ERROR),
        "advertencias": diag.cuenta(severidad=ADVERTENCIA),
        "notas": diag.cuenta(severidad=NOTA),
        "lineas": fuente.count("\n") + 1 if fuente else 0,
        "caracteres": len(fuente),
        "tiempo_ms": round((time.perf_counter() - inicio) * 1000, 2),
    }
    resultado["ok"] = resultado["resumen"]["errores"] == 0
    return resultado


def _metrica(clave: str, r: dict) -> str:
    try:
        if clave == "lexico" and "lexico" in r:
            return f"{len(r['lexico']['tokens'])} tokens"
        if clave == "sintactico" and "sintactico" in r:
            return f"{r['sintactico']['nodos']} nodos"
        if clave == "semantico" and "semantico" in r:
            n = sum(1 for s in r["semantico"]["simbolos"] if not s["biblioteca"])
            return f"{n} símbolos"
        if clave == "intermedio" and r.get("intermedio", {}).get("disponible"):
            return f"{r['intermedio']['total']} instrucciones"
        if clave == "optimizacion" and r.get("optimizacion", {}).get("disponible"):
            return f"−{r['optimizacion']['reduccion']} %"
    except (KeyError, TypeError):
        pass
    return ""
