"""
Árbol de sintaxis abstracta (AST).

Se usa una sola clase de nodo genérica con campos con nombre. Cada nodo tiene
una «clase» (If, While, Binaria, Identificador…), su posición en el código y
un diccionario ordenado de campos. Un campo puede contener un valor simple
(el nombre de una variable, un operador), un nodo hijo o una lista de nodos.

Ventajas de este diseño:
  * todas las fases recorren el árbol con el mismo patrón «visitante»
    (un método visitar_<Clase> por cada tipo de nodo);
  * la serialización a JSON para la interfaz es genérica: los campos que
    contienen nodos se convierten en aristas con nombre (condición, cuerpo…).
"""
from __future__ import annotations

from typing import Any, Iterator

from .tipos import Tipo


class Nodo:
    __slots__ = ("clase", "linea", "columna", "campos", "tipo", "es_lvalue",
                 "valor_constante", "simbolo", "archivo")

    def __init__(self, clase: str, linea: int = 0, columna: int = 0, **campos: Any):
        self.clase = clase
        self.linea = linea
        self.columna = columna
        self.campos = campos
        self.tipo: Tipo | None = None          # anotado por el analizador semántico
        self.es_lvalue = False
        self.valor_constante = None            # resultado del plegado de constantes
        self.simbolo = None                    # símbolo al que hace referencia
        self.archivo = ""                      # "" = programa; "<stdio.h>" = encabezado

    def __getattr__(self, nombre: str) -> Any:
        try:
            return object.__getattribute__(self, "campos")[nombre]
        except KeyError:
            raise AttributeError(f"El nodo {self.clase} no tiene el campo «{nombre}»") from None

    def get(self, nombre: str, defecto: Any = None) -> Any:
        return self.campos.get(nombre, defecto)

    def poner(self, nombre: str, valor: Any) -> None:
        self.campos[nombre] = valor

    def hijos(self) -> Iterator["Nodo"]:
        for valor in self.campos.values():
            if isinstance(valor, Nodo):
                yield valor
            elif isinstance(valor, list):
                for v in valor:
                    if isinstance(v, Nodo):
                        yield v

    def __repr__(self) -> str:
        return f"Nodo({self.clase}, l{self.linea})"


# --------------------------------------------------------------------------
# Presentación para la interfaz
# --------------------------------------------------------------------------
NOMBRES_ROL = {
    "declaraciones": "", "cuerpo": "cuerpo", "condicion": "condición", "entonces": "entonces",
    "sino": "si no", "inicio": "inicialización", "incremento": "incremento",
    "izquierdo": "izq.", "derecho": "der.", "operando": "", "destino": "destino",
    "valor": "valor", "funcion": "función", "argumentos": "arg.", "arreglo": "arreglo",
    "indice": "índice", "objeto": "objeto", "expresion": "", "si_verdadero": "si verdadero",
    "si_falso": "si falso", "sentencias": "", "parametros": "parámetros", "declaradores": "",
    "inicializador": "valor inicial", "elementos": "", "expresiones": "", "sentencia": "",
    "miembros": "", "enumeradores": "", "definiciones": "", "bits": "bits",
}


def etiqueta(n: Nodo) -> tuple[str, str]:
    """Texto principal y detalle que muestra el árbol de la interfaz."""
    c = n.clase
    g = n.campos.get
    if c == "Programa":
        return "Programa", ""
    if c == "Funcion":
        return f"Función {g('nombre')}", str(g("tipo_funcion")) if g("tipo_funcion") else ""
    if c == "Parametro":
        return f"Parámetro {g('nombre') or '(sin nombre)'}", str(g("tipo_decl") or "")
    if c == "Declaracion":
        return "Declaración", g("especificadores", "")
    if c == "Variable":
        t = g("tipo_decl")
        if t is not None and t.es_funcion:
            return f"Prototipo {g('nombre')}", str(t)
        return f"Variable {g('nombre')}", str(t or "")
    if c == "Typedef":
        return f"typedef {g('nombre')}", str(g("tipo_decl") or "")
    if c == "DefinicionStruct":
        t = g("tipo_decl")
        return (f"{t.palabra} {t.etiqueta or '(anónima)'}" if t else "struct"), "definición"
    if c == "Miembro":
        return f"Miembro {g('nombre') or '(anónimo)'}", str(g("tipo_decl") or "")
    if c == "DefinicionEnum":
        t = g("tipo_decl")
        return f"enum {t.etiqueta if t and t.etiqueta else '(anónima)'}", "definición"
    if c == "Enumerador":
        return f"Constante {g('nombre')}", ""
    if c == "Bloque":
        return "Bloque { }", ""
    if c == "If":
        return "if", ""
    if c == "While":
        return "while", ""
    if c == "DoWhile":
        return "do … while", ""
    if c == "For":
        return "for", ""
    if c == "Switch":
        return "switch", ""
    if c == "Case":
        return "case", ""
    if c == "Default":
        return "default", ""
    if c == "Break":
        return "break", ""
    if c == "Continue":
        return "continue", ""
    if c == "Return":
        return "return", ""
    if c == "Goto":
        return f"goto {g('etiqueta')}", ""
    if c == "Etiqueta":
        return f"Etiqueta {g('nombre')}:", ""
    if c == "SentenciaExpresion":
        return "Sentencia de expresión", ""
    if c == "Vacia":
        return "Sentencia vacía ;", ""
    if c == "Binaria":
        return f"Operación {g('op')}", ""
    if c == "Unaria":
        return f"Unaria {g('op')}", "prefija"
    if c == "Postfija":
        return f"Unaria {g('op')}", "postfija"
    if c == "Asignacion":
        return f"Asignación {g('op')}", ""
    if c == "Ternaria":
        return "Condicional ? :", ""
    if c == "Llamada":
        f = g("funcion")
        nombre = f.nombre if f is not None and f.clase == "Identificador" else ""
        return f"Llamada {nombre}()".replace(" ()", "()"), ""
    if c == "Indice":
        return "Subíndice [ ]", ""
    if c == "AccesoMiembro":
        return f"{'->' if g('flecha') else '.'}{g('miembro')}", "acceso a miembro"
    if c == "Conversion":
        return f"Conversión ({g('tipo_destino')})", ""
    if c == "Sizeof":
        return "sizeof", str(g("tipo_operando")) if g("tipo_operando") else ""
    if c == "Identificador":
        return g("nombre"), "identificador"
    if c == "Constante":
        return g("texto"), "constante"
    if c == "Cadena":
        texto = g("texto")
        return (texto if len(texto) <= 28 else texto[:26] + "…\""), "cadena"
    if c == "Coma":
        return "Operador coma", ""
    if c == "ListaInicializadores":
        return "{ inicializadores }", ""
    if c == "Designado":
        d = g("campo")
        return (f".{d} =" if d else "[ ] ="), "designador"
    if c == "LiteralCompuesto":
        return f"({g('tipo_destino')}){{…}}", "literal compuesto"
    if c == "Error":
        return "⟨error⟩", g("mensaje", "")
    return c, ""


def a_dict(n: Nodo, profundidad: int = 0, limite: int = 400) -> dict:
    """Convierte el subárbol en diccionarios serializables a JSON."""
    texto, detalle = etiqueta(n)
    d: dict[str, Any] = {"clase": n.clase, "etiqueta": texto, "linea": n.linea}
    if detalle:
        d["detalle"] = detalle
    if n.tipo is not None and n.clase not in ("Funcion",):
        d["tipo"] = str(n.tipo)
    if n.valor_constante is not None and n.clase not in ("Constante",):
        d["valor"] = n.valor_constante
    hijos = []
    if profundidad < limite:
        for campo, valor in n.campos.items():
            rol = NOMBRES_ROL.get(campo, campo)
            if isinstance(valor, Nodo):
                if valor.archivo:
                    continue
                h = a_dict(valor, profundidad + 1, limite)
                if rol:
                    h["rol"] = rol
                hijos.append(h)
            elif isinstance(valor, list):
                for i, v in enumerate(valor):
                    if isinstance(v, Nodo) and not v.archivo:
                        h = a_dict(v, profundidad + 1, limite)
                        if rol:
                            h["rol"] = f"{rol} {i + 1}" if rol in ("arg.",) else rol
                        hijos.append(h)
    if hijos:
        d["hijos"] = hijos
    return d


def contar_nodos(n: Nodo) -> int:
    if n.archivo:
        return 0
    return 1 + sum(contar_nodos(h) for h in n.hijos())


def profundidad(n: Nodo) -> int:
    hijos = [h for h in n.hijos() if not h.archivo]
    return 1 + (max(profundidad(h) for h in hijos) if hijos else 0)
