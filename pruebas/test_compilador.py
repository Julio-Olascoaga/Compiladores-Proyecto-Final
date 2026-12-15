"""
Pruebas automatizadas de Prisma.

    python -m unittest discover -s pruebas -v

Cubren cada fase por separado, la integración completa, la robustez ante
entradas arbitrarias y la equivalencia con gcc (si está instalado).
"""
from __future__ import annotations

import os
import random
import shutil
import sys
import unittest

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
from compilador.pipeline import analizar  # noqa: E402
from compilador.tokens import Cat  # noqa: E402


def lex(fuente: str):
    d = ColectorDiagnosticos()
    tokens, _ = analizar_lexico(fuente, d)
    return [t for t in tokens if t.cat != Cat.FIN], d


def leer(ruta: str) -> str:
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def compilar(fuente: str):
    d = ColectorDiagnosticos()
    toks, _ = analizar_lexico(fuente, d)
    toks, pp = preprocesar(toks, d)
    prog = analizar_sintaxis(toks, d)
    sem = analizar_semantica(prog, d, pp.encabezados)
    return prog, sem, d


def mensajes(d: ColectorDiagnosticos, severidad: str = "error") -> list[str]:
    return [x.mensaje for x in d.lista if x.severidad == severidad]


def correr(fuente: str, entrada: str = "") -> tuple[dict, dict]:
    prog, sem, d = compilar(fuente)
    assert not mensajes(d), mensajes(d)
    funciones, globales = generar_codigo(prog, sem)
    optimizadas, _ = optimizar_programa(funciones)
    return ejecutar(funciones, globales, entrada), ejecutar(optimizadas, globales, entrada)


# ==========================================================================
class PruebasLexico(unittest.TestCase):
    def test_categorias_y_valores(self):
        toks, d = lex("int x = 0x1F + 3.5e2f; char c = '\\n'; // comentario")
        self.assertEqual([t.cat for t in toks[:3]], [Cat.RESERVADA, Cat.IDENTIFICADOR, Cat.OPERADOR])
        self.assertEqual(toks[3].valor, 31)
        self.assertAlmostEqual(toks[5].valor, 350.0)
        self.assertEqual(toks[5].sufijo, "f")
        self.assertEqual(toks[-2].valor, 10)
        self.assertFalse(d.lista)

    def test_coincidencia_mas_larga(self):
        toks, _ = lex("a >>= b; c+++d; e->f; ...")
        lexemas = [t.lexema for t in toks]
        self.assertIn(">>=", lexemas)
        self.assertEqual(lexemas[4:8], ["c", "++", "+", "d"])
        self.assertIn("->", lexemas)
        self.assertIn("...", lexemas)

    def test_constantes_numericas(self):
        toks, _ = lex("10 012 0x10 10u 10L 1.5 .5 1e3 2.0f")
        self.assertEqual([t.valor for t in toks[:3]], [10, 10, 16])
        self.assertEqual(toks[3].sufijo, "u")
        self.assertEqual(toks[4].sufijo, "l")
        self.assertEqual([t.cat for t in toks[5:]], [Cat.REAL] * 4)

    def test_errores_lexicos(self):
        _, d = lex("int a = 09; int b = 12abc; char c = ''; int e = 3 @ 4; float f = 1.2.3;")
        errores = " | ".join(mensajes(d))
        self.assertIn("octal", errores)
        self.assertIn("12abc", errores)
        self.assertIn("vacía", errores)
        self.assertIn("@", errores)
        self.assertIn("1.2.3", errores)

    def test_cadenas_y_comentarios_sin_cerrar(self):
        _, d = lex('char *s = "hola;\nint x; /* sin cerrar')
        errores = " | ".join(mensajes(d))
        self.assertIn("Cadena literal sin cerrar", errores)
        self.assertIn("Comentario de bloque sin cerrar", errores)

    def test_escapes(self):
        toks, _ = lex(r'"a\tb\x41\101\"" ' + r"'\0'")
        self.assertEqual(toks[0].valor, 'a\tbAA"')
        self.assertEqual(toks[1].valor, 0)

    def test_posiciones(self):
        toks, _ = lex("int main() {\n    return 0;\n}")
        ret = next(t for t in toks if t.lexema == "return")
        self.assertEqual((ret.linea, ret.columna), (2, 5))

    def test_identificador_no_ascii(self):
        toks, d = lex("int año = 1;")
        self.assertEqual(toks[1].lexema, "año")
        self.assertTrue(any("año" in m for m in mensajes(d)))


class PruebasPreprocesador(unittest.TestCase):
    def expandir(self, fuente):
        d = ColectorDiagnosticos()
        toks, _ = analizar_lexico(fuente, d)
        salida, pp = preprocesar(toks, d)
        return " ".join(t.lexema for t in salida if not t.archivo and t.cat != Cat.FIN), pp, d

    def test_macros_de_objeto_y_funcion(self):
        texto, _, _ = self.expandir("#define N 10\n#define MAX(a,b) ((a)>(b)?(a):(b))\nint x = MAX(N, 3);")
        self.assertEqual(texto, "int x = ( ( 10 ) > ( 3 ) ? ( 10 ) : ( 3 ) ) ;")

    def test_operadores_almohadilla(self):
        texto, _, _ = self.expandir('#define S(x) #x\n#define P(a,b) a##b\nS(1 + 2) P(var, 7)')
        self.assertEqual(texto, '"1 + 2" var7')

    def test_compilacion_condicional(self):
        texto, pp, _ = self.expandir("#define A 2\n#if A > 1\nsi\n#else\nno\n#endif\n#ifdef B\nb\n#endif\n#if 0\nx\n#endif")
        self.assertEqual(texto, "si")
        self.assertIn(11, pp.lineas_excluidas)

    def test_recursion_de_macros(self):
        texto, _, _ = self.expandir("#define X X + 1\nX")
        self.assertEqual(texto, "X + 1")

    def test_include_inserta_declaraciones(self):
        _, pp, _ = self.expandir("#include <stdio.h>\n#include <miarchivo.h>")
        estados = {e["nombre"]: e["estado"] for e in pp.encabezados}
        self.assertEqual(estados["stdio.h"], "incluido")
        self.assertEqual(estados["miarchivo.h"], "desconocido")


class PruebasSintactico(unittest.TestCase):
    def test_programa_valido_sin_errores(self):
        _, _, d = compilar("int suma(int a, int b) { return a + b; }\nint main(void) { return suma(1, 2); }")
        self.assertEqual(mensajes(d), [])

    def test_precedencia(self):
        prog, _, _ = compilar("int f(int a, int b, int c) { return a + b * c - -a; }")
        ret = prog.declaraciones[0].cuerpo.sentencias[0].valor
        self.assertEqual(ret.op, "-")
        self.assertEqual(ret.izquierdo.op, "+")
        self.assertEqual(ret.izquierdo.derecho.op, "*")
        self.assertEqual(ret.derecho.clase, "Unaria")

    def test_asociatividad_de_asignacion(self):
        prog, _, _ = compilar("void f(void) { int a, b, c; a = b = c = 1; }")
        e = prog.declaraciones[0].cuerpo.sentencias[1].expresion
        self.assertEqual(e.destino.nombre, "a")
        self.assertEqual(e.valor.clase, "Asignacion")

    def test_declaradores_complejos(self):
        prog, _, _ = compilar("int *a[3]; int (*b)[3]; int (*f)(int, char *); char **argv;")
        tipos = [str(d.declaradores[0].tipo_decl) for d in prog.declaraciones if not d.archivo]
        self.assertEqual(tipos, ["int *[3]", "int (*)[3]", "int (*)(int, char *)", "char **"])

    def test_typedef_resuelve_ambiguedad(self):
        prog, _, d = compilar("typedef int T;\nvoid f(void) { T * x; }")
        self.assertEqual(mensajes(d), [])
        decl = prog.declaraciones[-1].cuerpo.sentencias[0]
        self.assertEqual(decl.clase, "Declaracion")

    def test_recuperacion_de_errores(self):
        fuente = "int main(void) {\n  int x = 10\n  int y = 20;\n  if (x > y {\n  }\n  return 0\n}\n"
        _, _, d = compilar(fuente)
        errores = [(x.linea, x.mensaje) for x in d.lista if x.severidad == "error"]
        self.assertEqual([e[0] for e in errores], [2, 4, 6])
        self.assertIn("Falta «;»", errores[0][1])
        self.assertIn("«)»", errores[1][1])

    def test_sugerencia_palabra_reservada(self):
        _, _, d = compilar("int main(void) { retunr 0; }")
        self.assertTrue(any("return" in x.sugerencia for x in d.lista))

    def test_llave_sin_cerrar(self):
        _, _, d = compilar("int main(void) {\n  int x = 1;\n")
        self.assertTrue(any("llave de cierre" in m for m in mensajes(d)))


class PruebasSemantico(unittest.TestCase):
    def errores(self, fuente):
        _, _, d = compilar(fuente)
        texto = lambda sev: " | ".join(f"{x.mensaje} {x.sugerencia}" for x in d.lista if x.severidad == sev)
        return texto("error"), texto("advertencia")

    def test_no_declarado_y_redeclaracion(self):
        e, _ = self.errores("int main(void) { int a; int a; b = 1; return 0; }")
        self.assertIn("Redeclaración de «a»", e)
        self.assertIn("«b» no ha sido declarado", e)

    def test_tipos_incompatibles(self):
        e, a = self.errores("struct P { int x; };\nint main(void) { struct P p; int n; char s[4];"
                            " n = p; s = \"ab\"; n = 2.5; n % 1.5; return 0; }")
        self.assertIn("Tipos incompatibles", e)
        self.assertIn("arreglo completo", e)
        self.assertIn("«%» requiere operandos enteros", e)
        self.assertIn("se pierde la parte decimal", a)

    def test_contexto_de_sentencias(self):
        e, _ = self.errores("int main(void) { break; continue; switch (1) { case 1: case 1: ; } return 0; }")
        self.assertIn("«break» fuera", e)
        self.assertIn("«continue» fuera", e)
        self.assertIn("case» duplicado", e)

    def test_funciones(self):
        e, a = self.errores("int f(int x) { if (x) return 1; }\nvoid g(void) { return 3; }\n"
                            "int main(void) { f(1, 2); h(); return 0; }")
        self.assertIn("Demasiados argumentos", e)
        self.assertIn("es void y no debe devolver", e)
        self.assertIn("«h» no ha sido declarada", e)
        self.assertIn("puede llegar al final", a)

    def test_miembros_y_punteros(self):
        e, _ = self.errores("struct P { int x; };\nint main(void) { struct P p; struct P *q = &p; int n = 0;"
                            " p.y = 1; q.x = 2; p->x = 3; *n = 4; return 0; }")
        self.assertIn("no tiene un miembro llamado «y»", e)
        self.assertIn("use «->»", e)
        self.assertIn("«->» se usa con punteros", e)
        self.assertIn("No se puede desreferenciar", e)

    def test_printf_y_scanf(self):
        _, a = self.errores("#include <stdio.h>\nint main(void) { int n; double d;"
                            " scanf(\"%d\", n); scanf(\"%f\", &d); printf(\"%d %d\\n\", n); printf(\"%d\", d); return 0; }")
        self.assertIn("Use «&n»", a)
        self.assertIn("%lf", a)
        self.assertIn("2 especificador(es)", a)
        self.assertIn("espera un entero", a)

    def test_include_faltante(self):
        _, a = self.errores("int main(void) { printf(\"hola\"); return 0; }")
        self.assertIn("sin incluir <stdio.h>", a)

    def test_variables_sin_uso_y_sin_inicializar(self):
        _, a = self.errores("int main(void) { int x; int y; int z; z = 1; return x; }")
        self.assertIn("«x» puede usarse sin haber sido inicializada", a)
        self.assertIn("«y» se declara pero nunca se utiliza", a)
        self.assertIn("«z» se le asigna un valor que nunca se utiliza", a)

    def test_tabla_de_simbolos(self):
        _, sem, _ = compilar("int g;\nint f(int a) { int b; { int b; } return a + b; }")
        propios = [s for s in sem.tabla.todos if not s.archivo]
        nombres = [(s.nombre, s.categoria, s.ambito.nivel) for s in propios]
        self.assertIn(("g", "variable", 0), nombres)
        self.assertIn(("a", "parámetro", 1), nombres)
        self.assertEqual(sum(1 for s in propios if s.nombre == "b"), 2)
        b_interna = [s for s in propios if s.nombre == "b"][1]
        self.assertEqual(b_interna.nombre_ir, "b.1")

    def test_disposicion_de_estructuras(self):
        _, sem, _ = compilar("struct S { char c; double d; int i; };")
        s = sem.estructuras[0]
        self.assertEqual([c.desplazamiento for c in s.campos], [0, 8, 16])
        self.assertEqual(s.tamano_bytes, 24)


class PruebasCodigoIntermedio(unittest.TestCase):
    def tac(self, fuente, funcion="main"):
        prog, sem, d = compilar(fuente)
        self.assertEqual(mensajes(d), [])
        funciones, _ = generar_codigo(prog, sem)
        return [q.texto() for f in funciones if f.nombre == funcion for q in f.instrucciones]

    def test_expresion_aritmetica(self):
        codigo = self.tac("int main(void) { int a = 1, b = 2, c = 3, x; x = a + b * c; return x; }")
        self.assertIn("t1 = b * c", codigo)
        self.assertIn("x = a + t1", codigo)

    def test_cortocircuito(self):
        codigo = self.tac("int main(void) { int a = 1, b = 0; if (a && b) a = 5; return a; }")
        self.assertIn("ifFalse a goto L1", codigo)
        self.assertIn("ifFalse b goto L1", codigo)
        self.assertLess(codigo.index("ifFalse a goto L1"), codigo.index("ifFalse b goto L1"))

    def test_arreglos_y_conversiones(self):
        codigo = self.tac("int main(void) { int v[4]; double d; int i = 2; v[i] = 7; d = v[i]; return 0; }")
        self.assertIn("t1 = i * 4", codigo)
        self.assertIn("v[t1] = 7", codigo)
        self.assertTrue(any(c.startswith("d = (double)") for c in codigo))

    def test_llamadas(self):
        codigo = self.tac("int f(int a, int b) { return a - b; }\nint main(void) { return f(3, 4); }")
        self.assertEqual(codigo[1:4], ["param 3", "param 4", "t1 = call f, 2"])


class PruebasOptimizacion(unittest.TestCase):
    def optimizado(self, fuente, funcion="main"):
        prog, sem, d = compilar(fuente)
        funciones, _ = generar_codigo(prog, sem)
        opt, registro = optimizar_programa(funciones)
        texto = [q.texto() for f in opt if f.nombre == funcion for q in f.instrucciones]
        return texto, {r["tecnica"] for r in registro}

    def test_plegado_y_propagacion(self):
        codigo, tecnicas = self.optimizado("int main(void) { int a = 4; int b = a * 2 + 1; return b; }")
        self.assertIn("return 9", codigo)
        self.assertIn("Propagación de constantes", tecnicas)
        self.assertIn("Plegado de constantes", tecnicas)

    def test_codigo_muerto_e_inalcanzable(self):
        codigo, tecnicas = self.optimizado(
            "int main(void) { int x = 5; int muerta = x * 3; if (0) { x = 9; } while (0) { x++; } return x; }")
        self.assertFalse(any("muerta" in c for c in codigo))
        self.assertFalse(any("9" in c for c in codigo))
        self.assertIn("Eliminación de código muerto", tecnicas)

    def test_subexpresion_comun_y_fuerza(self):
        _, tecnicas = self.optimizado("int f(int a, int b) { return (a + b) * (a + b) + a * 8; }", "f")
        self.assertIn("Eliminación de subexpresiones comunes", tecnicas)
        self.assertIn("Reducción de fuerza", tecnicas)

    def test_no_altera_variables_con_alias(self):
        a, b = correr("#include <stdio.h>\nvoid poner(int *p) { *p = 42; }\n"
                      "int main(void) { int x = 1; poner(&x); printf(\"%d\\n\", x); return 0; }")
        self.assertEqual(a["salida"], "42\n")
        self.assertEqual(b["salida"], "42\n")


class PruebasMaquinaVirtual(unittest.TestCase):
    def test_salida_y_entrada(self):
        a, b = correr("#include <stdio.h>\nint main(void) { int n, s = 0; while (scanf(\"%d\", &n) == 1) s += n;"
                      " printf(\"suma=%d\\n\", s); return 0; }", "1 2 3 4")
        self.assertEqual(a["salida"], "suma=10\n")
        self.assertEqual(a["salida"], b["salida"])
        self.assertLessEqual(b["pasos"], a["pasos"])

    def test_limite_de_pasos(self):
        prog, sem, _ = compilar("int main(void) { while (1) { } return 0; }")
        funciones, globales = generar_codigo(prog, sem)
        r = ejecutar(funciones, globales, "", limite=5000)
        self.assertIn("límite", r["error"])

    def test_recursion(self):
        a, _ = correr("#include <stdio.h>\nint fib(int n) { return n < 2 ? n : fib(n-1) + fib(n-2); }\n"
                      "int main(void) { printf(\"%d\", fib(15)); return 0; }")
        self.assertEqual(a["salida"], "610")


class PruebasRobustez(unittest.TestCase):
    """La herramienta nunca debe fallar, sin importar el texto que reciba."""

    def sin_error_interno(self, fuente):
        r = analizar(fuente, ejecutar_programa=False)
        internos = [d for d in r["diagnosticos"] if "interno" in d["mensaje"]]
        self.assertEqual(internos, [], fuente[:200])
        return r

    def test_entradas_degeneradas(self):
        for fuente in ["", " ", "\n\n", "{", "}", "(((((", "int", "int main(", "#", "#include",
                       "#define", "#if", "'", '"', "/*", "int x = ;", "struct { int; };",
                       "int main(void) { return; }", "\x00\x01\x02", "ñññ", "a" * 5000]:
            self.sin_error_interno(fuente)

    def test_texto_aleatorio(self):
        generador = random.Random(2026)
        alfabeto = "intcharfloatvoidstructifelsewhileforreturn(){}[];,=+-*/%<>!&|^~?:.#\"' \n0123456789xyz_"
        for _ in range(250):
            fuente = "".join(generador.choice(alfabeto) for _ in range(generador.randint(1, 300)))
            self.sin_error_interno(fuente)

    def test_mutaciones_de_programas_validos(self):
        generador = random.Random(7)
        base = leer(os.path.join(RAIZ, "ejemplos", "04_estructuras_listas.c"))
        for _ in range(120):
            lista = list(base)
            for _ in range(generador.randint(1, 6)):
                i = generador.randrange(len(lista))
                accion = generador.random()
                if accion < 0.4:
                    del lista[i]
                elif accion < 0.8:
                    lista.insert(i, generador.choice(";{}()[]*&=,"))
                else:
                    lista[i] = generador.choice("abc01 ")
            self.sin_error_interno("".join(lista))

    def test_anidamiento_profundo(self):
        r = self.sin_error_interno("int main(void) { int x = " + "(" * 300 + "1" + ")" * 300 + "; return x; }")
        self.assertTrue(r["ok"])

    def test_ejemplos_validos_sin_errores(self):
        carpeta = os.path.join(RAIZ, "ejemplos")
        for nombre in sorted(os.listdir(carpeta)):
            if nombre.endswith(".c") and "error" not in nombre:
                r = analizar(leer(os.path.join(carpeta, nombre)), ejecutar_programa=False)
                self.assertTrue(r["ok"], f"{nombre}: {r['diagnosticos'][:2]}")


@unittest.skipUnless(shutil.which("gcc"), "gcc no está instalado")
class PruebasEquivalenciaConGcc(unittest.TestCase):
    """El código intermedio (original y optimizado) produce la misma salida que gcc."""

    def test_corpus(self):
        sys.path.insert(0, os.path.join(RAIZ, "pruebas"))
        import diferencial
        for ruta in diferencial.casos_por_defecto():
            with self.subTest(programa=os.path.basename(ruta)):
                entrada = diferencial.ENTRADAS.get(os.path.basename(ruta), "")
                esperado = diferencial.compilar_y_ejecutar(ruta, entrada)
                a, b, errores = diferencial.prisma(ruta, entrada)
                self.assertFalse(errores)
                self.assertIsNone(a["error"])
                self.assertEqual(a["salida"], b["salida"])
                if esperado is not None:      # p. ej. <conio.h> no existe en gcc de Linux
                    self.assertEqual(a["salida"], esperado)


if __name__ == "__main__":
    unittest.main(verbosity=2)
