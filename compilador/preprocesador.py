"""
Preprocesador.

Procesa las directivas que el analizador léxico entregó como tokens de tipo
«Directiva»:

* #include <…>  inserta el encabezado resumido de la biblioteca estándar.
* #define / #undef  macros de objeto («#define N 10») y de función
  («#define MAX(a,b) ((a)>(b)?(a):(b))»), con los operadores # y ##.
* #if / #ifdef / #ifndef / #elif / #else / #endif  compilación condicional.
* #pragma, #error, #warning, #line.

La expansión de macros usa el método de «conjuntos ocultos» (hide sets) de
Prosser: cada token recuerda qué macros lo produjeron, y una macro nunca se
vuelve a expandir dentro de su propia expansión. Así «#define X X+1» no
provoca una recursión infinita.
"""
from __future__ import annotations

import ast
import operator
import re
from collections import deque
from dataclasses import dataclass, replace

from .biblioteca import ENCABEZADOS, ENCABEZADOS_SIN_CONTENIDO
from .diagnosticos import ColectorDiagnosticos
from .lexico import AnalizadorLexico
from .tokens import Cat, Token

FASE = "preprocesador"
LIMITE_EXPANSIONES = 20000


@dataclass
class Macro:
    nombre: str
    parametros: list[str] | None      # None = macro de objeto
    variadica: bool
    cuerpo: list[Token]
    linea: int
    archivo: str

    @property
    def texto_cuerpo(self) -> str:
        return " ".join(t.lexema for t in self.cuerpo)

    def firma(self) -> str:
        if self.parametros is None:
            return self.nombre
        params = list(self.parametros) + (["..."] if self.variadica else [])
        return f"{self.nombre}({', '.join(params)})"


class ErrorPreprocesador(Exception):
    pass


class Preprocesador:
    def __init__(self, diag: ColectorDiagnosticos):
        self.diag = diag
        self.macros: dict[str, Macro] = {}
        self.encabezados: list[dict] = []
        self._incluidos: set[str] = set()
        self.lineas_excluidas: set[int] = set()
        self.expansiones = 0
        self.usos_macros: dict[str, int] = {}

    # ------------------------------------------------------------ utilidades
    def _error(self, msg, tok: Token, sug=""):
        if not tok.archivo:
            self.diag.error(FASE, msg, tok.linea, tok.columna, sug)

    def _aviso(self, msg, tok: Token, sug=""):
        if not tok.archivo:
            self.diag.advertencia(FASE, msg, tok.linea, tok.columna, sug)

    def _nota(self, msg, tok: Token, sug=""):
        if not tok.archivo:
            self.diag.nota(FASE, msg, tok.linea, tok.columna, sug)

    def _lexear(self, texto: str, base: Token) -> list[Token]:
        lex = AnalizadorLexico(texto, self.diag, archivo=base.archivo,
                               linea_inicial=base.linea, columna_inicial=base.columna,
                               reportar=not base.archivo)
        lex.inicio_linea = False
        toks = lex.analizar()
        return [t for t in toks if t.cat != Cat.FIN]

    # ------------------------------------------------------------ recorrido principal
    def procesar(self, tokens: list[Token]) -> list[Token]:
        entrada: deque[Token] = deque(tokens)
        salida: list[Token] = []
        # Pila de compilación condicional: [rama_activa, alguna_rama_tomada, padre_activo, token]
        pila: list[list] = []
        activo = True
        fin = tokens[-1] if tokens else Token(Cat.FIN, "", 1, 1)

        while entrada:
            tok = entrada.popleft()
            if tok.cat == Cat.FIN:
                break
            if tok.cat == Cat.DIRECTIVA:
                activo = self._directiva(tok, pila, activo, entrada)
                continue
            if not activo:
                if not tok.archivo:
                    self.lineas_excluidas.add(tok.linea)
                continue
            if tok.cat == Cat.IDENTIFICADOR and tok.lexema in self.macros \
                    and tok.lexema not in tok.ocultos:
                if self._expandir(tok, entrada):
                    continue
            salida.append(tok)

        for nivel in pila:
            self._error(f"Falta #endif para la directiva «{nivel[3].lexema}»", nivel[3])
        salida.append(fin)
        return salida

    # ------------------------------------------------------------ directivas
    def _directiva(self, tok: Token, pila: list, activo: bool, entrada: deque) -> bool:
        texto = tok.lexema
        m = re.match(r"#\s*([A-Za-z_]\w*)?\s*(.*)$", texto, re.S)
        nombre = (m.group(1) or "") if m else ""
        resto = (m.group(2) or "").strip() if m else ""

        # --- compilación condicional: se procesa incluso en zonas inactivas
        if nombre in ("if", "ifdef", "ifndef"):
            if activo:
                if nombre == "if":
                    cond = self._evaluar_if(resto, tok)
                else:
                    ident = resto.split()[0] if resto.split() else ""
                    if not ident:
                        self._error(f"#{nombre} requiere un nombre de macro", tok)
                    cond = (ident in self.macros) == (nombre == "ifdef")
                pila.append([cond, cond, True, tok])
                return cond
            pila.append([False, True, False, tok])
            if not tok.archivo:
                self.lineas_excluidas.add(tok.linea)
            return False
        if nombre in ("elif", "else"):
            if not pila:
                self._error(f"#{nombre} sin #if previo", tok)
                return activo
            nivel = pila[-1]
            if not nivel[2] or nivel[1]:
                nivel[0] = False
            else:
                cond = True if nombre == "else" else self._evaluar_if(resto, tok)
                nivel[0] = cond
                nivel[1] = cond
            return nivel[0] and nivel[2]
        if nombre == "endif":
            if not pila:
                self._error("#endif sin #if previo", tok)
                return activo
            nivel = pila.pop()
            return nivel[2]

        if not activo:
            if not tok.archivo:
                self.lineas_excluidas.add(tok.linea)
            return activo

        if nombre == "include":
            self._include(resto, tok, entrada)
        elif nombre == "define":
            self._define(texto, tok)
        elif nombre == "undef":
            ident = resto.split()[0] if resto.split() else ""
            self.macros.pop(ident, None)
        elif nombre == "pragma":
            self._nota(f"Directiva «#pragma {resto}» ignorada por el analizador", tok)
        elif nombre == "error":
            self._error(f"#error: {resto}", tok)
        elif nombre == "warning":
            self._aviso(f"#warning: {resto}", tok)
        elif nombre == "line" or nombre == "":
            pass
        else:
            self._error(f"Directiva de preprocesador desconocida «#{nombre}»", tok,
                        "Las directivas válidas son #include, #define, #undef, #if, #ifdef, "
                        "#ifndef, #elif, #else, #endif, #pragma, #error y #line.")
        return activo

    def _include(self, resto: str, tok: Token, entrada: deque) -> None:
        m = re.match(r'[<"]([^>"]+)[>"]', resto)
        if not m:
            self._error(f"Directiva #include mal formada: «{tok.lexema}»", tok,
                        'Use #include <archivo.h> o #include "archivo.h".')
            return
        nombre = m.group(1).strip()
        sistema = resto.startswith("<")
        registro = {"nombre": nombre, "linea": tok.linea, "sistema": sistema,
                    "estado": "incluido"}
        if nombre in ENCABEZADOS:
            if nombre not in self._incluidos:
                self._incluidos.add(nombre)
                base = Token(Cat.DIRECTIVA, "", 1, 1, archivo=f"<{nombre}>")
                lex = AnalizadorLexico(ENCABEZADOS[nombre], self.diag, archivo=f"<{nombre}>",
                                       reportar=False)
                toks = [t for t in lex.analizar() if t.cat != Cat.FIN]
                entrada.extendleft(reversed(toks))
                del base
            else:
                registro["estado"] = "repetido"
        elif nombre in ENCABEZADOS_SIN_CONTENIDO:
            registro["estado"] = "sin declaraciones relevantes"
        elif sistema:
            registro["estado"] = "desconocido"
            self._aviso(f"El encabezado <{nombre}> no forma parte de la biblioteca que "
                        f"conoce la herramienta; sus declaraciones no estarán disponibles", tok)
        else:
            registro["estado"] = "local (no disponible)"
            self._nota(f'El encabezado local "{nombre}" no se puede abrir desde el analizador; '
                       f'las funciones que declare se reportarán como no declaradas', tok,
                       "Copie su contenido al inicio del programa para analizarlo completo.")
        self.encabezados.append(registro)

    def _define(self, texto: str, tok: Token) -> None:
        m = re.match(r"#\s*define\s+([A-Za-z_]\w*)(\()?", texto)
        if not m:
            self._error("#define requiere un nombre de macro válido", tok)
            return
        nombre = m.group(1)
        parametros: list[str] | None = None
        variadica = False
        resto = texto[m.end():]
        if m.group(2):  # macro de función: «(» pegado al nombre
            cierre = resto.find(")")
            if cierre < 0:
                self._error(f"Falta «)» en la lista de parámetros de la macro «{nombre}»", tok)
                return
            lista = [p.strip() for p in resto[:cierre].split(",") if p.strip()]
            parametros = []
            for p in lista:
                if p == "...":
                    variadica = True
                elif re.match(r"^[A-Za-z_]\w*$", p):
                    parametros.append(p)
                else:
                    self._error(f"Parámetro de macro no válido «{p}»", tok)
            resto = resto[cierre + 1:]
        cuerpo = self._lexear(resto, tok) if resto.strip() else []
        nueva = Macro(nombre, parametros, variadica, cuerpo, tok.linea, tok.archivo)
        previa = self.macros.get(nombre)
        if previa and (previa.texto_cuerpo != nueva.texto_cuerpo or previa.parametros != parametros):
            self._aviso(f"Redefinición de la macro «{nombre}» (definida antes en la línea "
                        f"{previa.linea})", tok)
        if nombre in ("defined",):
            self._error("«defined» no puede usarse como nombre de macro", tok)
            return
        self.macros[nombre] = nueva

    # ------------------------------------------------------------ expansión
    def _expandir(self, tok: Token, entrada: deque) -> bool:
        """Expande la macro nombrada por «tok». Devuelve False si no aplica."""
        macro = self.macros[tok.lexema]
        self.expansiones += 1
        if self.expansiones > LIMITE_EXPANSIONES:
            if self.expansiones == LIMITE_EXPANSIONES + 1:
                self._error("Se alcanzó el límite de expansiones de macros", tok)
            return False
        ocultos = tok.ocultos | {macro.nombre}

        if macro.parametros is None:
            resultado = [self._situar(t, tok, ocultos) for t in macro.cuerpo]
        else:
            if not entrada or not entrada[0].es("("):
                return False  # nombre de macro de función usado sin paréntesis
            argumentos = self._recolectar_argumentos(tok, entrada)
            if argumentos is None:
                return True
            n = len(macro.parametros)
            if n == 0 and argumentos == [[]]:
                argumentos = []
            if len(argumentos) < n or (len(argumentos) > n and not macro.variadica):
                self._error(f"La macro «{macro.nombre}» espera {n} argumento(s) y recibió "
                            f"{len(argumentos)}", tok)
                return True
            variadicos: list[Token] = []
            if macro.variadica:
                for i, arg in enumerate(argumentos[n:]):
                    if i:
                        variadicos.append(Token(Cat.DELIMITADOR, ",", tok.linea, tok.columna,
                                                desc="Separador"))
                    variadicos.extend(arg)
            resultado = self._sustituir(macro, argumentos[:n], variadicos, tok, ocultos)

        self.usos_macros[macro.nombre] = self.usos_macros.get(macro.nombre, 0) + 1
        entrada.extendleft(reversed(resultado))
        return True

    def _situar(self, t: Token, invocacion: Token, ocultos: frozenset) -> Token:
        return replace(t, linea=invocacion.linea, columna=invocacion.columna,
                       archivo=invocacion.archivo,
                       macro=invocacion.macro or self._nombre_macro(invocacion),
                       ocultos=t.ocultos | ocultos)

    @staticmethod
    def _nombre_macro(t: Token) -> str:
        return t.lexema

    def _recolectar_argumentos(self, tok: Token, entrada: deque) -> list[list[Token]] | None:
        entrada.popleft()  # «(»
        args: list[list[Token]] = [[]]
        nivel = 0
        while entrada:
            t = entrada[0]
            if t.cat == Cat.FIN:
                break
            entrada.popleft()
            if t.cat == Cat.DIRECTIVA:
                continue
            if t.es("("):
                nivel += 1
            elif t.es(")"):
                if nivel == 0:
                    return args
                nivel -= 1
            elif t.es(",") and nivel == 0:
                args.append([])
                continue
            args[-1].append(t)
        self._error(f"Llamada a la macro «{tok.lexema}» sin «)» de cierre", tok)
        return None

    def _expandir_lista(self, toks: list[Token]) -> list[Token]:
        """Expande completamente una lista aislada de tokens (argumentos, #if)."""
        entrada = deque(toks)
        salida: list[Token] = []
        while entrada:
            t = entrada.popleft()
            if t.cat == Cat.IDENTIFICADOR and t.lexema in self.macros and t.lexema not in t.ocultos:
                if self._expandir(t, entrada):
                    continue
            salida.append(t)
        return salida

    def _sustituir(self, macro: Macro, args: list[list[Token]], variadicos: list[Token],
                   tok: Token, ocultos: frozenset) -> list[Token]:
        params = {p: i for i, p in enumerate(macro.parametros or [])}

        def argumento(nombre: str) -> list[Token] | None:
            if nombre in params:
                return args[params[nombre]]
            if nombre == "__VA_ARGS__" and macro.variadica:
                return variadicos
            return None

        salida: list[Token] = []
        cuerpo = macro.cuerpo
        i = 0
        while i < len(cuerpo):
            t = cuerpo[i]
            # Operador # : convierte el argumento en cadena.
            if t.es("#") and i + 1 < len(cuerpo) and argumento(cuerpo[i + 1].lexema) is not None:
                arg = argumento(cuerpo[i + 1].lexema) or []
                texto = "".join((" " if k and a.espacio else "") + a.lexema for k, a in enumerate(arg))
                lex = '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'
                salida.append(Token(Cat.CADENA, lex, tok.linea, tok.columna, texto,
                                    "Cadena de caracteres"))
                i += 2
                continue
            # Operador ## : concatena el token anterior con el siguiente.
            if t.es("##") and salida and i + 1 < len(cuerpo):
                siguiente = cuerpo[i + 1]
                derecho = argumento(siguiente.lexema)
                texto_der = (derecho[0].lexema if derecho else "") if derecho is not None else siguiente.lexema
                izquierdo = salida.pop()
                nuevos = self._lexear(izquierdo.lexema + texto_der, tok)
                salida.extend(nuevos)
                if derecho is not None and len(derecho) > 1:
                    salida.extend(derecho[1:])
                i += 2
                continue
            arg = argumento(t.lexema) if t.cat == Cat.IDENTIFICADOR else None
            siguiente_es_pegado = i + 1 < len(cuerpo) and cuerpo[i + 1].es("##")
            if arg is not None:
                salida.extend(arg if siguiente_es_pegado else self._expandir_lista(list(arg)))
            else:
                salida.append(t)
            i += 1
        return [self._situar(t, tok, ocultos) for t in salida]

    # ------------------------------------------------------------ evaluación de #if
    def _evaluar_if(self, texto: str, tok: Token) -> bool:
        toks = self._lexear(texto, tok)
        # Sustituye «defined X» y «defined(X)» antes de expandir macros.
        resueltos: list[Token] = []
        i = 0
        while i < len(toks):
            t = toks[i]
            if t.cat == Cat.IDENTIFICADOR and t.lexema == "defined":
                if i + 1 < len(toks) and toks[i + 1].es("("):
                    nombre = toks[i + 2].lexema if i + 2 < len(toks) else ""
                    i += 4
                else:
                    nombre = toks[i + 1].lexema if i + 1 < len(toks) else ""
                    i += 2
                resueltos.append(Token(Cat.ENTERO, "1" if nombre in self.macros else "0",
                                       t.linea, t.columna, 1 if nombre in self.macros else 0))
                continue
            resueltos.append(t)
            i += 1
        expandidos = self._expandir_lista(resueltos)
        partes = []
        for t in expandidos:
            if t.cat == Cat.IDENTIFICADOR:
                partes.append("0")
            elif t.cat in (Cat.ENTERO, Cat.CARACTER):
                partes.append(str(t.valor or 0))
            elif t.cat == Cat.REAL:
                partes.append(str(t.valor))
            else:
                partes.append({"&&": " and ", "||": " or ", "!": " not ", "/": "//"}
                              .get(t.lexema, t.lexema))
        expresion = " ".join(partes)
        try:
            return bool(_evaluar_constante_python(expresion))
        except Exception:
            self._aviso(f"No se pudo evaluar la condición de «#if {texto}»; se considera falsa", tok)
            return False


_OPERADORES_PY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.LShift: operator.lshift,
    ast.RShift: operator.rshift, ast.BitAnd: operator.and_, ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
}
_COMPARADORES_PY = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}


def _evaluar_constante_python(expresion: str):
    """Evalúa de forma segura una expresión entera (solo números y operadores)."""
    arbol = ast.parse(expresion, mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPERADORES_PY:
            return _OPERADORES_PY[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            if isinstance(n.op, ast.Not):
                return int(not v)
            if isinstance(n.op, ast.USub):
                return -v
            if isinstance(n.op, ast.UAdd):
                return v
            if isinstance(n.op, ast.Invert):
                return ~v
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return int(all(vals)) if isinstance(n.op, ast.And) else int(any(vals))
        if isinstance(n, ast.Compare):
            izq = ev(n.left)
            for op, der in zip(n.ops, n.comparators):
                d = ev(der)
                if not _COMPARADORES_PY[type(op)](izq, d):
                    return 0
                izq = d
            return 1
        raise ValueError("expresión no admitida")

    return ev(arbol)


def preprocesar(tokens: list[Token], diag: ColectorDiagnosticos) -> tuple[list[Token], Preprocesador]:
    pp = Preprocesador(diag)
    salida = pp.procesar(tokens)
    return salida, pp
