"""
Vocabulario del lenguaje C: categorías léxicas, palabras reservadas,
operadores y delimitadores.

Estas tablas son el «alfabeto» que reconoce el analizador léxico. Cada entrada
incluye una descripción en español que la interfaz muestra en la tabla de
tokens.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


class Cat:
    """Categorías léxicas (clases de token)."""
    RESERVADA = "Palabra reservada"
    IDENTIFICADOR = "Identificador"
    ENTERO = "Constante entera"
    REAL = "Constante real"
    CARACTER = "Constante de carácter"
    CADENA = "Cadena literal"
    OPERADOR = "Operador"
    DELIMITADOR = "Delimitador"
    DIRECTIVA = "Directiva del preprocesador"
    FIN = "Fin de archivo"


# --------------------------------------------------------------------------
# Palabras reservadas de C (C89, C99 y C11) agrupadas por función.
# --------------------------------------------------------------------------
_TIPOS = ["void", "char", "short", "int", "long", "float", "double",
          "signed", "unsigned", "_Bool", "_Complex", "_Imaginary"]
_ALMACENAMIENTO = ["auto", "register", "static", "extern", "typedef", "_Thread_local"]
_CALIFICADORES = ["const", "volatile", "restrict", "_Atomic"]
_FUNCION = ["inline", "_Noreturn"]
_CONTROL = ["if", "else", "switch", "case", "default", "while", "do", "for",
            "break", "continue", "return", "goto"]
_COMPUESTOS = ["struct", "union", "enum"]
_OTRAS = ["sizeof", "_Alignas", "_Alignof", "_Generic", "_Static_assert"]

PALABRAS_RESERVADAS: dict[str, str] = {}
for _p in _TIPOS:
    PALABRAS_RESERVADAS[_p] = "Especificador de tipo"
for _p in _ALMACENAMIENTO:
    PALABRAS_RESERVADAS[_p] = "Clase de almacenamiento"
for _p in _CALIFICADORES:
    PALABRAS_RESERVADAS[_p] = "Calificador de tipo"
for _p in _FUNCION:
    PALABRAS_RESERVADAS[_p] = "Especificador de función"
for _p in _CONTROL:
    PALABRAS_RESERVADAS[_p] = "Control de flujo"
for _p in _COMPUESTOS:
    PALABRAS_RESERVADAS[_p] = "Tipo compuesto"
for _p in _OTRAS:
    PALABRAS_RESERVADAS[_p] = "Operador / construcción especial"

ESPECIFICADORES_TIPO = set(_TIPOS)
CALIFICADORES = set(_CALIFICADORES)
ALMACENAMIENTO = set(_ALMACENAMIENTO)


# --------------------------------------------------------------------------
# Operadores y delimitadores. El analizador aplica la regla de la
# «coincidencia más larga» (maximal munch), por eso se ordenan por longitud.
# --------------------------------------------------------------------------
OPERADORES: dict[str, str] = {
    # aritméticos
    "+": "Aritmético: suma / signo positivo",
    "-": "Aritmético: resta / signo negativo",
    "*": "Aritmético: multiplicación / indirección",
    "/": "Aritmético: división",
    "%": "Aritmético: módulo",
    "++": "Incremento",
    "--": "Decremento",
    # relacionales
    "==": "Relacional: igual a",
    "!=": "Relacional: distinto de",
    "<": "Relacional: menor que",
    ">": "Relacional: mayor que",
    "<=": "Relacional: menor o igual",
    ">=": "Relacional: mayor o igual",
    # lógicos
    "&&": "Lógico: conjunción (Y)",
    "||": "Lógico: disyunción (O)",
    "!": "Lógico: negación",
    # a nivel de bits
    "&": "Bits: AND / dirección de",
    "|": "Bits: OR",
    "^": "Bits: XOR",
    "~": "Bits: complemento",
    "<<": "Bits: desplazamiento a la izquierda",
    ">>": "Bits: desplazamiento a la derecha",
    # asignación
    "=": "Asignación simple",
    "+=": "Asignación compuesta (suma)",
    "-=": "Asignación compuesta (resta)",
    "*=": "Asignación compuesta (multiplicación)",
    "/=": "Asignación compuesta (división)",
    "%=": "Asignación compuesta (módulo)",
    "&=": "Asignación compuesta (AND)",
    "|=": "Asignación compuesta (OR)",
    "^=": "Asignación compuesta (XOR)",
    "<<=": "Asignación compuesta (desplazamiento izq.)",
    ">>=": "Asignación compuesta (desplazamiento der.)",
    # acceso y otros
    ".": "Acceso a miembro",
    "->": "Acceso a miembro mediante puntero",
    "?": "Condicional ternario",
    ":": "Condicional ternario / etiqueta",
    "#": "Preprocesador: convertir a cadena",
    "##": "Preprocesador: concatenación de tokens",
}

DELIMITADORES: dict[str, str] = {
    "(": "Paréntesis de apertura",
    ")": "Paréntesis de cierre",
    "[": "Corchete de apertura",
    "]": "Corchete de cierre",
    "{": "Llave de apertura",
    "}": "Llave de cierre",
    ";": "Fin de sentencia",
    ",": "Separador",
    "...": "Elipsis (argumentos variables)",
}

# Todos los signos de puntuación, del más largo al más corto.
PUNTUACION = sorted(list(OPERADORES) + list(DELIMITADORES), key=len, reverse=True)

OPERADORES_ASIGNACION = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="}


@dataclass
class Token:
    """Unidad léxica producida por el escáner."""
    cat: str
    lexema: str
    linea: int
    columna: int
    valor: Any = None
    desc: str = ""
    sufijo: str = ""                     # sufijo de constante numérica (u, l, f...)
    archivo: str = ""                    # vacío = programa del usuario; «<stdio.h>» = encabezado
    macro: Optional[str] = None          # macro de la que proviene (tras la expansión)
    ocultos: frozenset = field(default_factory=frozenset)  # evita recursión de macros
    espacio: bool = False                # ¿había espacio en blanco antes del token?

    def es(self, *lexemas: str) -> bool:
        """¿Es este token uno de los signos o palabras reservadas indicados?"""
        return self.cat in (Cat.OPERADOR, Cat.DELIMITADOR, Cat.RESERVADA) and self.lexema in lexemas

    @property
    def es_identificador(self) -> bool:
        return self.cat == Cat.IDENTIFICADOR

    def a_dict(self, indice: int) -> dict:
        d = {
            "n": indice,
            "lexema": self.lexema,
            "categoria": self.cat,
            "descripcion": self.desc,
            "linea": self.linea,
            "columna": self.columna,
        }
        if self.valor is not None and self.cat in (Cat.ENTERO, Cat.REAL, Cat.CARACTER):
            d["valor"] = self.valor
        return d

    def __repr__(self) -> str:  # útil al depurar
        return f"Token({self.cat}, {self.lexema!r}, {self.linea}:{self.columna})"
