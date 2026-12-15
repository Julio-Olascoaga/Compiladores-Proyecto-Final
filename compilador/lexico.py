"""
Fase 1 · Análisis léxico.

El escáner recorre el texto fuente carácter por carácter y lo agrupa en
tokens. Está escrito a mano como la implementación directa de un autómata
finito determinista (AFD): el primer carácter decide a qué sub-autómata se
entra (identificador, número, cadena, carácter, comentario, directiva o
signo de puntuación) y cada método consume caracteres mientras la transición
siga siendo válida. Para los operadores se aplica la regla de la coincidencia
más larga («maximal munch»): ante «>>=» se reconoce un solo token y no tres.

Los errores léxicos no detienen el análisis: se registran y el escáner
continúa con el siguiente carácter (recuperación en modo pánico).
"""
from __future__ import annotations

import re

from .diagnosticos import ColectorDiagnosticos
from .tokens import (Cat, Token, PALABRAS_RESERVADAS, OPERADORES,
                     DELIMITADORES, PUNTUACION)

FASE = "léxica"

ESCAPES_SIMPLES = {
    "n": 10, "t": 9, "r": 13, "0": 0, "\\": 92, "'": 39, '"': 34,
    "a": 7, "b": 8, "f": 12, "v": 11, "?": 63, "e": 27,
}

RE_ENTERO = re.compile(
    r"^(?P<num>0[xX][0-9a-fA-F]+|0[bB][01]+|0[0-7]*|[1-9][0-9]*)"
    r"(?P<suf>[uU](?:ll|LL|[lL])?|(?:ll|LL|[lL])[uU]?)?$")
RE_REAL = re.compile(
    r"^(?P<num>(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+)"
    r"(?P<suf>[fFlL])?$")
RE_REAL_HEX = re.compile(r"^0[xX][0-9a-fA-F]*\.?[0-9a-fA-F]*[pP][+-]?[0-9]+[fFlL]?$")


def es_inicio_identificador(c: str) -> bool:
    return c == "_" or c.isalpha()


def es_parte_identificador(c: str) -> bool:
    return c == "_" or c.isalnum()


class AnalizadorLexico:
    def __init__(self, fuente: str, diag: ColectorDiagnosticos | None = None,
                 archivo: str = "", linea_inicial: int = 1, columna_inicial: int = 1,
                 reportar: bool = True):
        self.src = fuente.replace("\r\n", "\n").replace("\r", "\n")
        self.diag = diag or ColectorDiagnosticos()
        self.archivo = archivo
        self.reportar = reportar
        self.i = 0
        self.linea = linea_inicial
        self.col = columna_inicial
        self.inicio_linea = True
        self.tokens: list[Token] = []
        self.comentarios = 0
        self.hubo_espacio = False

    # ------------------------------------------------------------ utilidades
    def car(self, k: int = 0) -> str:
        j = self.i + k
        return self.src[j] if j < len(self.src) else ""

    def avanzar(self, n: int = 1) -> None:
        for _ in range(n):
            if self.i >= len(self.src):
                return
            if self.src[self.i] == "\n":
                self.linea += 1
                self.col = 1
            else:
                self.col += 1
            self.i += 1

    def error(self, mensaje: str, linea: int, col: int, sugerencia: str = "") -> None:
        if self.reportar:
            self.diag.error(FASE, mensaje, linea, col, sugerencia)

    def advertencia(self, mensaje: str, linea: int, col: int, sugerencia: str = "") -> None:
        if self.reportar:
            self.diag.advertencia(FASE, mensaje, linea, col, sugerencia)

    def emitir(self, cat: str, lexema: str, linea: int, col: int, valor=None,
               desc: str = "", sufijo: str = "") -> Token:
        t = Token(cat, lexema, linea, col, valor, desc, sufijo, archivo=self.archivo,
                  espacio=self.hubo_espacio)
        self.hubo_espacio = False
        self.tokens.append(t)
        return t

    # ------------------------------------------------------------ autómata principal
    def analizar(self) -> list[Token]:
        while self.i < len(self.src):
            c = self.car()
            # Empalme de líneas: una barra invertida al final de la línea la une con la siguiente.
            if c == "\\" and self.car(1) == "\n":
                self.avanzar(2)
                continue
            if c == "\n":
                self.avanzar()
                self.inicio_linea = True
                self.hubo_espacio = True
                continue
            if c in " \t\f\v":
                self.avanzar()
                self.hubo_espacio = True
                continue
            if c == "/" and self.car(1) == "/":
                self.comentario_de_linea()
                self.hubo_espacio = True
                continue
            if c == "/" and self.car(1) == "*":
                self.comentario_de_bloque()
                self.hubo_espacio = True
                continue
            if c == "#" and self.inicio_linea:
                self.directiva()
                continue

            self.inicio_linea = False
            if c in "LuU" and self._prefijo_literal():
                continue
            if es_inicio_identificador(c):
                self.identificador()
            elif c.isdigit() or (c == "." and self.car(1).isdigit()):
                self.numero()
            elif c == '"':
                self.cadena()
            elif c == "'":
                self.caracter()
            else:
                self.puntuacion()

        self.emitir(Cat.FIN, "", self.linea, self.col, desc="Marca de fin de archivo")
        return self.tokens

    # ------------------------------------------------------------ comentarios
    def comentario_de_linea(self) -> None:
        self.comentarios += 1
        while self.i < len(self.src) and self.car() != "\n":
            if self.car() == "\\" and self.car(1) == "\n":
                self.avanzar(2)
                continue
            self.avanzar()

    def comentario_de_bloque(self) -> None:
        self.comentarios += 1
        linea, col = self.linea, self.col
        self.avanzar(2)
        while self.i < len(self.src):
            if self.car() == "*" and self.car(1) == "/":
                self.avanzar(2)
                return
            if self.car() == "/" and self.car(1) == "*":
                self.advertencia("Se encontró «/*» dentro de un comentario de bloque; "
                                 "los comentarios de C no se anidan",
                                 self.linea, self.col)
            self.avanzar()
        self.error("Comentario de bloque sin cerrar", linea, col,
                   "Agregue «*/» al final del comentario.")

    # ------------------------------------------------------------ directivas
    def directiva(self) -> None:
        """Lee una línea lógica completa que empieza con «#» (sin comentarios)."""
        linea, col = self.linea, self.col
        partes: list[str] = []
        en_cadena: str | None = None
        while self.i < len(self.src):
            c = self.car()
            if c == "\\" and self.car(1) == "\n":
                self.avanzar(2)
                partes.append(" ")
                continue
            if c == "\n":
                break
            if en_cadena:
                partes.append(c)
                if c == "\\":
                    partes.append(self.car(1))
                    self.avanzar(2)
                    continue
                if c == en_cadena:
                    en_cadena = None
                self.avanzar()
                continue
            if c in "\"'":
                en_cadena = c
            elif c == "/" and self.car(1) == "/":
                self.comentario_de_linea()
                break
            elif c == "/" and self.car(1) == "*":
                self.comentario_de_bloque()
                partes.append(" ")
                continue
            partes.append(c)
            self.avanzar()
        texto = "".join(partes).strip()
        nombre = re.match(r"#\s*([A-Za-z_]*)", texto)
        clave = nombre.group(1) if nombre else ""
        desc = f"Directiva #{clave}" if clave else "Directiva nula"
        self.emitir(Cat.DIRECTIVA, texto, linea, col, valor=clave, desc=desc)
        self.inicio_linea = True

    # ------------------------------------------------------------ identificadores
    def _prefijo_literal(self) -> bool:
        """Literales con prefijo: L'a', u"…", U"…", u8"…"."""
        for pref in ("u8", "L", "u", "U"):
            if self.src.startswith(pref, self.i):
                sig = self.car(len(pref))
                if sig in "\"'" and sig:
                    if sig == '"':
                        self.cadena(prefijo=pref)
                    else:
                        self.caracter(prefijo=pref)
                    return True
        return False

    def identificador(self) -> None:
        linea, col = self.linea, self.col
        inicio = self.i
        while self.i < len(self.src) and es_parte_identificador(self.car()):
            self.avanzar()
        lexema = self.src[inicio:self.i]
        if lexema in PALABRAS_RESERVADAS:
            self.emitir(Cat.RESERVADA, lexema, linea, col, desc=PALABRAS_RESERVADAS[lexema])
            return
        no_ascii = sorted({c for c in lexema if ord(c) > 127})
        if no_ascii:
            self.error(f"El identificador «{lexema}» contiene caracteres fuera del juego básico "
                       f"de C: {' '.join(no_ascii)}", linea, col,
                       "Use solo letras sin acentos (a–z, A–Z), dígitos y guion bajo; "
                       "por ejemplo «anio» en lugar de «año».")
        self.emitir(Cat.IDENTIFICADOR, lexema, linea, col, desc="Identificador")

    # ------------------------------------------------------------ números
    def numero(self) -> None:
        """Se lee un «número de preprocesamiento» completo y después se valida.

        Así una secuencia como «12abc» o «3.4.5» se reporta como una sola
        constante mal formada, en lugar de partirse en tokens sin sentido.
        """
        linea, col = self.linea, self.col
        inicio = self.i
        self.avanzar()
        while self.i < len(self.src):
            c = self.car()
            if c in "eEpP" and self.car(1) in "+-" and self.car(1):
                es_hex = self.src[inicio:inicio + 2].lower() == "0x"
                if (c in "eE" and not es_hex) or c in "pP":
                    self.avanzar(2)
                    continue
            if es_parte_identificador(c) or c == ".":
                self.avanzar()
                continue
            break
        lexema = self.src[inicio:self.i]

        m = RE_ENTERO.match(lexema)
        if m:
            num, suf = m.group("num"), m.group("suf") or ""
            if num[:2] in ("0x", "0X"):
                valor, base = int(num, 16), "hexadecimal"
            elif num[:2] in ("0b", "0B"):
                valor, base = int(num[2:], 2), "binaria"
                self.advertencia(f"Las constantes binarias («{lexema}») son una extensión de "
                                 f"GCC, no forman parte de C estándar", linea, col)
            elif len(num) > 1 and num[0] == "0":
                valor, base = int(num, 8), "octal"
            else:
                valor, base = int(num), "decimal"
            desc = f"Entero {base}" + (f" con sufijo «{suf}»" if suf else "")
            self.emitir(Cat.ENTERO, lexema, linea, col, valor, desc, suf.lower())
            return

        m = RE_REAL.match(lexema)
        if m:
            suf = m.group("suf") or ""
            valor = float(m.group("num"))
            tipo = {"f": "float", "l": "long double"}.get(suf.lower(), "double")
            self.emitir(Cat.REAL, lexema, linea, col, valor, f"Real de tipo {tipo}", suf.lower())
            return

        if RE_REAL_HEX.match(lexema):
            try:
                valor = float.fromhex(lexema.rstrip("fFlL"))
            except ValueError:
                valor = 0.0
            self.emitir(Cat.REAL, lexema, linea, col, valor, "Real hexadecimal", "")
            return

        # Diagnóstico específico de la constante mal formada.
        if re.match(r"^0[0-7]*[89][0-9]*$", lexema):
            msg = f"Dígito no válido en la constante octal «{lexema}»"
            sug = "Las constantes que empiezan con 0 son octales y solo admiten dígitos 0–7."
        elif re.match(r"^0[xX]$", lexema):
            msg = f"La constante hexadecimal «{lexema}» no tiene dígitos"
            sug = "Escriba al menos un dígito hexadecimal después de 0x."
        elif lexema.count(".") > 1:
            msg = f"Constante real mal formada «{lexema}»: tiene más de un punto decimal"
            sug = ""
        elif re.match(r"^[0-9.]+[eE][+-]?$", lexema):
            msg = f"El exponente de «{lexema}» no tiene dígitos"
            sug = ""
        elif re.match(r"^[0-9]", lexema) and re.search(r"[A-Za-z_]", lexema):
            msg = f"Constante numérica mal formada «{lexema}»"
            sug = "Los identificadores no pueden comenzar con un dígito."
        else:
            msg = f"Constante numérica mal formada «{lexema}»"
            sug = ""
        self.error(msg, linea, col, sug)
        self.emitir(Cat.ENTERO, lexema, linea, col, 0, "Constante no válida")

    # ------------------------------------------------------------ cadenas y caracteres
    def _escape(self) -> int | None:
        """Interpreta una secuencia de escape; el cursor está sobre la «\\»."""
        linea, col = self.linea, self.col
        self.avanzar()
        c = self.car()
        if c in ESCAPES_SIMPLES:
            self.avanzar()
            if c == "0" and self.car() in "01234567" and self.car():
                # \0 seguido de más dígitos: es un escape octal
                valor = 0
                n = 0
                while n < 2 and self.car() in "01234567" and self.car():
                    valor = valor * 8 + int(self.car())
                    self.avanzar()
                    n += 1
                return valor
            return ESCAPES_SIMPLES[c]
        if c in "1234567":
            valor = 0
            n = 0
            while n < 3 and self.car() in "01234567" and self.car():
                valor = valor * 8 + int(self.car())
                self.avanzar()
                n += 1
            return valor
        if c == "x":
            self.avanzar()
            digitos = ""
            while self.car() and self.car() in "0123456789abcdefABCDEF":
                digitos += self.car()
                self.avanzar()
            if not digitos:
                self.error("La secuencia de escape «\\x» no tiene dígitos hexadecimales", linea, col)
                return 0
            return int(digitos, 16) & 0xFF
        if c == "\n" or not c:
            return None
        self.advertencia(f"Secuencia de escape desconocida «\\{c}»", linea, col,
                         "Las secuencias válidas son \\n, \\t, \\r, \\0, \\\\, \\', \\\", \\a, \\b, "
                         "\\f, \\v, \\? y las formas octal y hexadecimal.")
        self.avanzar()
        return ord(c)

    def cadena(self, prefijo: str = "") -> None:
        linea, col = self.linea, self.col
        inicio = self.i
        self.avanzar(len(prefijo) + 1)
        valor: list[str] = []
        while True:
            c = self.car()
            if not c or c == "\n":
                self.error("Cadena literal sin cerrar", linea, col,
                           "Agregue la comilla doble de cierre antes del final de la línea.")
                break
            if c == "\\":
                if self.car(1) == "\n":
                    self.avanzar(2)
                    continue
                v = self._escape()
                if v is not None:
                    valor.append(chr(v))
                continue
            if c == '"':
                self.avanzar()
                break
            valor.append(c)
            self.avanzar()
        lexema = self.src[inicio:self.i]
        desc = "Cadena de caracteres" + (f" (prefijo {prefijo})" if prefijo else "")
        self.emitir(Cat.CADENA, lexema, linea, col, "".join(valor), desc)

    def caracter(self, prefijo: str = "") -> None:
        linea, col = self.linea, self.col
        inicio = self.i
        self.avanzar(len(prefijo) + 1)
        valores: list[int] = []
        cerrado = False
        while True:
            c = self.car()
            if not c or c == "\n":
                break
            if c == "\\":
                v = self._escape()
                if v is not None:
                    valores.append(v)
                continue
            if c == "'":
                self.avanzar()
                cerrado = True
                break
            valores.append(ord(c))
            self.avanzar()
        lexema = self.src[inicio:self.i]
        if not cerrado:
            self.error("Constante de carácter sin cerrar", linea, col,
                       "Agregue la comilla simple de cierre.")
        elif not valores:
            self.error("Constante de carácter vacía «''»", linea, col,
                       "Una constante de carácter debe contener exactamente un carácter.")
        elif len(valores) > 1:
            self.advertencia(f"Constante de varios caracteres {lexema}; su valor depende "
                             f"de la implementación", linea, col,
                             "Si quería una cadena, use comillas dobles.")
        valor = 0
        for v in valores:
            valor = (valor << 8) | (v & 0xFF)
        if len(valores) == 1 and valores[0] > 127 and not prefijo:
            valor = valores[0] - 256 if valores[0] < 256 else valores[0]
        self.emitir(Cat.CARACTER, lexema, linea, col, valor, "Carácter")

    # ------------------------------------------------------------ puntuación
    def puntuacion(self) -> None:
        linea, col = self.linea, self.col
        for signo in PUNTUACION:
            if self.src.startswith(signo, self.i):
                self.avanzar(len(signo))
                if signo in DELIMITADORES:
                    self.emitir(Cat.DELIMITADOR, signo, linea, col, desc=DELIMITADORES[signo])
                else:
                    self.emitir(Cat.OPERADOR, signo, linea, col, desc=OPERADORES[signo])
                return
        c = self.car()
        nombre = {"@": "arroba", "$": "signo de pesos", "`": "acento grave",
                  "\\": "barra invertida"}.get(c)
        visible = f"«{c}»" + (f" ({nombre})" if nombre else f" (U+{ord(c):04X})")
        self.error(f"Carácter no reconocido {visible}", linea, col,
                   "Este carácter no pertenece al alfabeto de C fuera de cadenas o comentarios.")
        self.avanzar()


def analizar_lexico(fuente: str, diag: ColectorDiagnosticos) -> tuple[list[Token], dict]:
    """Punto de entrada de la fase léxica. Devuelve los tokens y estadísticas."""
    lex = AnalizadorLexico(fuente, diag)
    tokens = lex.analizar()
    lineas = fuente.count("\n") + 1 if fuente else 0
    stats = {"comentarios": lex.comentarios, "lineas": lineas}
    return tokens, stats
