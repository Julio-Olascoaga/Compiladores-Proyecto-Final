"""
Fase 3 · Análisis semántico.

Recorre el AST con el patrón visitante y comprueba que el programa tenga
sentido más allá de su forma:

* Tabla de símbolos con ámbitos anidados (global → función → bloques). Cada
  ámbito es un diccionario; la búsqueda recorre la cadena de ámbitos desde el
  más interno hasta el global (regla de alcance léxico de C).
* Verificación de tipos de cada expresión, con las conversiones aritméticas
  usuales, la decadencia de arreglos a punteros y la noción de «lvalue»
  modificable.
* Comprobaciones de contexto: break/continue fuera de ciclos, case fuera de
  switch, valores de case duplicados, return incompatible, goto a etiquetas
  inexistentes, funciones que pueden terminar sin return, código
  inalcanzable, variables no usadas o usadas sin inicializar, formatos de
  printf/scanf que no coinciden con los argumentos, etc.

Cada expresión queda anotada con su tipo (nodo.tipo) y, si es constante, con
su valor (nodo.valor_constante). El generador de código intermedio usa esas
anotaciones.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .arbol import Nodo
from .biblioteca import ENCABEZADOS, FUNCION_A_ENCABEZADO, MACRO_A_ENCABEZADO
from .diagnosticos import ColectorDiagnosticos
from .inicializadores import Aplanador, es_arreglo_de_char
from .tipos import (Tipo, TipoBasico, TipoPuntero, TipoArreglo, TipoFuncion, TipoStruct, TipoEnum,
                    INT, UINT, LONG, ULONG, DOUBLE, FLOAT, CHAR, VOID, ERROR, SIZE_T,
                    tamano_de, alineacion_de, calcular_disposicion, conversion_aritmetica,
                    promover, decaer, compatibles, es_puntero_void)
from .tokens import Cat

FASE = "semántica"


# ==========================================================================
# Tabla de símbolos
# ==========================================================================
@dataclass(eq=False)
class Simbolo:
    nombre: str
    categoria: str
    tipo: Tipo
    ambito: "Ambito"
    linea: int
    columna: int
    archivo: str = ""
    almacenamiento: Optional[str] = None
    inicializado: bool = False
    definido: bool = False
    lecturas: list = field(default_factory=list)
    escrituras: int = 0
    direccion_tomada: bool = False
    valor: Any = None
    desplazamiento: Optional[int] = None
    nombre_ir: str = ""
    implicito: bool = False
    aviso_no_inicializado: bool = False

    @property
    def es_global(self) -> bool:
        return self.ambito.nivel == 0 or self.almacenamiento in ("static", "extern")

    def a_dict(self) -> dict:
        d = {
            "nombre": self.nombre,
            "categoria": self.categoria,
            "tipo": str(self.tipo),
            "ambito": self.ambito.nombre,
            "nivel": self.ambito.nivel,
            "linea": self.linea,
            "usos": sorted(set(self.lecturas)),
            "biblioteca": bool(self.archivo),
            "origen": self.archivo,
        }
        tam = tamano_de(self.tipo) if self.categoria in ("variable", "parámetro") else None
        if tam is not None:
            d["tamano"] = tam
        if self.desplazamiento is not None:
            d["desplazamiento"] = self.desplazamiento
        if self.valor is not None:
            d["valor"] = self.valor
        if self.almacenamiento:
            d["almacenamiento"] = self.almacenamiento
        if self.categoria == "función":
            d["definida"] = self.definido
        return d


class Ambito:
    def __init__(self, nombre: str, nivel: int, padre: Optional["Ambito"], linea: int = 0,
                 funcion: Optional[str] = None):
        self.nombre = nombre
        self.nivel = nivel
        self.padre = padre
        self.linea = linea
        self.funcion = funcion
        self.simbolos: dict[str, Simbolo] = {}
        self.desplazamiento = 0   # siguiente posición libre en el registro de activación

    def buscar(self, nombre: str) -> Optional[Simbolo]:
        a: Optional[Ambito] = self
        while a is not None:
            if nombre in a.simbolos:
                return a.simbolos[nombre]
            a = a.padre
        return None


class TablaSimbolos:
    def __init__(self):
        self.global_ = Ambito("global", 0, None)
        self.actual = self.global_
        self.ambitos: list[Ambito] = [self.global_]
        self.todos: list[Simbolo] = []
        self.marco_actual: Optional[Ambito] = None   # ámbito de la función (para desplazamientos)

    def entrar(self, nombre: str, linea: int, funcion: Optional[str] = None) -> Ambito:
        nuevo = Ambito(nombre, self.actual.nivel + 1, self.actual, linea,
                       funcion or self.actual.funcion)
        self.ambitos.append(nuevo)
        self.actual = nuevo
        return nuevo

    def salir(self) -> None:
        if self.actual.padre is not None:
            self.actual = self.actual.padre

    def buscar(self, nombre: str) -> Optional[Simbolo]:
        return self.actual.buscar(nombre)

    def agregar(self, s: Simbolo) -> None:
        s.ambito.simbolos[s.nombre] = s
        self.todos.append(s)

    def visibles(self) -> list[str]:
        nombres: set[str] = set()
        a: Optional[Ambito] = self.actual
        while a is not None:
            nombres.update(n for n, s in a.simbolos.items()
                           if not s.archivo or s.categoria == "función")
            a = a.padre
        return sorted(nombres)


# ==========================================================================
# Utilidades
# ==========================================================================
ANCHOS = {"_Bool": 8, "char": 8, "short": 16, "int": 32, "long": 64, "long long": 64}


def ajustar_entero(v: int, t: Tipo) -> int:
    """Reproduce el desbordamiento de los enteros de C (aritmética modular)."""
    if not isinstance(v, int):
        return v
    nombre = getattr(t, "nombre", "int")
    if nombre == "_Bool":
        return 1 if v else 0
    bits = ANCHOS.get(nombre, 32)
    v &= (1 << bits) - 1
    if not getattr(t, "sin_signo", False) and v >= 1 << (bits - 1):
        v -= 1 << bits
    return v


def division_c(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def plegar_binaria(op: str, a, b, t: Tipo):
    """Evalúa en tiempo de compilación una operación entre constantes."""
    try:
        if op in ("&&", "||"):
            return int(bool(a) and bool(b)) if op == "&&" else int(bool(a) or bool(b))
        if op in ("==", "!=", "<", ">", "<=", ">="):
            return int({"==": a == b, "!=": a != b, "<": a < b, ">": a > b,
                        "<=": a <= b, ">=": a >= b}[op])
        if t.es_real:
            a, b = float(a), float(b)
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                return None if b == 0 else a / b
            return None
        a, b = int(a), int(b)
        if op == "+":
            r = a + b
        elif op == "-":
            r = a - b
        elif op == "*":
            r = a * b
        elif op == "/":
            if b == 0:
                return None
            r = division_c(a, b)
        elif op == "%":
            if b == 0:
                return None
            r = a - b * division_c(a, b)
        elif op == "<<":
            if b < 0 or b >= 64:
                return None
            r = a << b
        elif op == ">>":
            if b < 0 or b >= 64:
                return None
            r = a >> b
        elif op == "&":
            r = a & b
        elif op == "|":
            r = a | b
        elif op == "^":
            r = a ^ b
        else:
            return None
        return ajustar_entero(r, t)
    except (TypeError, ValueError, OverflowError):
        return None


_cache_encabezados: dict[str, dict[str, Tipo]] = {}


def tipos_de_encabezado(nombre: str) -> dict[str, Tipo]:
    """Analiza un encabezado resumido para obtener los tipos de sus funciones."""
    if nombre in _cache_encabezados:
        return _cache_encabezados[nombre]
    from .lexico import AnalizadorLexico
    from .preprocesador import Preprocesador
    from .sintactico import AnalizadorSintactico
    diag = ColectorDiagnosticos()
    toks = AnalizadorLexico(ENCABEZADOS[nombre], diag, archivo=f"<{nombre}>", reportar=False).analizar()
    toks = Preprocesador(diag).procesar(toks)
    prog = AnalizadorSintactico(toks, diag).programa()
    tipos: dict[str, Tipo] = {}
    for d in prog.declaraciones:
        for v in d.get("declaradores", []) or []:
            if v.clase == "Variable":
                tipos[v.nombre] = v.tipo_decl
    _cache_encabezados[nombre] = tipos
    return tipos


RE_FORMATO = re.compile(r"%([-+ #0]*)(\*|\d+)?(?:\.(\*|\d+))?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGaAcspn%\[])")
FAMILIA_PRINTF = {"printf": 0, "fprintf": 1, "sprintf": 1, "snprintf": 2, "printf_s": 0}
FAMILIA_SCANF = {"scanf": 0, "fscanf": 1, "sscanf": 1}


# ==========================================================================
# Analizador
# ==========================================================================
class AnalizadorSemantico:
    def __init__(self, diag: ColectorDiagnosticos, encabezados: list[dict] | None = None,
                 parcial: bool = False):
        self.diag = diag
        self.parcial = parcial      # hubo errores léxicos o sintácticos: se omiten avisos de «sin uso»
        self.tabla = TablaSimbolos()
        self.funcion: Optional[Simbolo] = None
        self.retorno: Tipo = VOID
        self.profundidad_break = 0
        self.profundidad_continue = 0
        self.switches: list[dict] = []
        self.etiquetas: dict[str, int] = {}
        self.gotos: list[Nodo] = []
        self.funciones_posteriores: dict[str, Nodo] = {}
        self.encabezados = {e["nombre"] for e in (encabezados or [])}
        self.no_declarados: set[str] = set()
        self.estructuras: list[TipoStruct] = []
        self.desplazamiento_global = 0
        self.nombres_ir_usados: dict[str, int] = {}
        self.funciones: list[Simbolo] = []

    # ---------------------------------------------------------------- reportes
    def error(self, n: Nodo, msg: str, sug: str = "") -> None:
        if not n.archivo:
            self.diag.error(FASE, msg, n.linea, n.columna, sug)

    def aviso(self, n: Nodo, msg: str, sug: str = "") -> None:
        if not n.archivo:
            self.diag.advertencia(FASE, msg, n.linea, n.columna, sug)

    def nota(self, n: Nodo, msg: str, sug: str = "") -> None:
        if not n.archivo:
            self.diag.nota(FASE, msg, n.linea, n.columna, sug)

    # ---------------------------------------------------------------- símbolos
    def _nombre_ir(self, nombre: str, global_: bool) -> str:
        if global_:
            return nombre
        clave = f"{self.funcion.nombre if self.funcion else ''}::{nombre}"
        n = self.nombres_ir_usados.get(clave, 0)
        self.nombres_ir_usados[clave] = n + 1
        return nombre if n == 0 else f"{nombre}.{n}"

    def _reservar_memoria(self, s: Simbolo) -> None:
        tam = tamano_de(s.tipo)
        if tam is None:
            return
        al = alineacion_de(s.tipo)
        if s.es_global:
            d = self.desplazamiento_global
            if d % al:
                d += al - d % al
            s.desplazamiento = d
            self.desplazamiento_global = d + tam
        else:
            marco = self.tabla.marco_actual or self.tabla.actual
            d = marco.desplazamiento
            if d % al:
                d += al - d % al
            s.desplazamiento = d
            marco.desplazamiento = d + tam

    def declarar(self, n: Nodo, nombre: str, categoria: str, tipo: Tipo,
                 almacenamiento: Optional[str] = None) -> Simbolo:
        ambito = self.tabla.actual
        previo = ambito.simbolos.get(nombre)
        if previo is not None and not previo.implicito:
            if self._redeclaracion_valida(previo, categoria, tipo, almacenamiento):
                return previo
            donde = f" (declarado en la línea {previo.linea})" if not previo.archivo else \
                f" (declarado en {previo.archivo})"
            if previo.categoria == categoria == "función" or (previo.tipo.es_funcion and tipo.es_funcion):
                self.error(n, f"Tipos en conflicto para «{nombre}»: «{tipo}» frente a «{previo.tipo}»{donde}")
            else:
                self.error(n, f"Redeclaración de «{nombre}» en el mismo ámbito{donde}",
                           "Use otro nombre o elimine una de las declaraciones.")
            return previo
        if previo is not None and previo.implicito:
            previo.implicito = False
            previo.tipo = tipo
            previo.linea, previo.columna = n.linea, n.columna
            previo.archivo = n.archivo
            return previo
        s = Simbolo(nombre, categoria, tipo, ambito, n.linea, n.columna, n.archivo, almacenamiento)
        s.nombre_ir = self._nombre_ir(nombre, ambito.nivel == 0 or almacenamiento == "static"
                                      or categoria in ("función",))
        self.tabla.agregar(s)
        return s

    def _redeclaracion_valida(self, previo: Simbolo, categoria: str, tipo: Tipo,
                              almacenamiento: Optional[str]) -> bool:
        if previo.categoria != categoria:
            return False
        if categoria == "función":
            return compatibles(previo.tipo, tipo)
        if categoria == "tipo (typedef)":
            return compatibles(previo.tipo, tipo)
        if previo.ambito.nivel == 0 and categoria == "variable":
            # Declaraciones tentativas y extern en ámbito global
            if compatibles(previo.tipo, tipo):
                if isinstance(previo.tipo, TipoArreglo) and previo.tipo.tamano is None:
                    previo.tipo = tipo
                return True
        return False

    def buscar(self, nombre: str) -> Optional[Simbolo]:
        return self.tabla.buscar(nombre)

    # ---------------------------------------------------------------- tipos
    def resolver_tipo(self, t: Tipo, n: Nodo, global_: bool = False, contexto: str = "") -> Tipo:
        """Evalúa los tamaños de arreglo pendientes y calcula disposiciones de struct."""
        if isinstance(t, TipoArreglo):
            self.resolver_tipo(t.base, n, global_, contexto)
            if t.expr_tamano is not None and t.tamano is None:
                self.expr(t.expr_tamano)
                v = t.expr_tamano.valor_constante
                if isinstance(v, int):
                    if v <= 0:
                        self.error(n, f"El tamaño del arreglo {contexto}debe ser mayor que cero "
                                      f"(se indicó {v})")
                    else:
                        t.tamano = v
                elif t.expr_tamano.tipo is not None and not t.expr_tamano.tipo.es_error:
                    if not t.expr_tamano.tipo.es_entero:
                        self.error(n, f"El tamaño del arreglo {contexto}debe ser un entero "
                                      f"(se recibió {t.expr_tamano.tipo})")
                    elif global_:
                        self.error(n, f"El tamaño de un arreglo global {contexto}debe ser una "
                                      f"expresión constante",
                                   "Use una constante literal o una macro (#define N 10).")
                    else:
                        self.nota(n, f"Arreglo de longitud variable (VLA) {contexto.strip()}: su tamaño "
                                     f"se conoce solo en tiempo de ejecución")
        elif isinstance(t, TipoPuntero):
            # Los punteros pueden apuntar a tipos incompletos; solo resolvemos arreglos internos.
            if isinstance(t.base, TipoArreglo):
                self.resolver_tipo(t.base, n, global_, contexto)
        elif isinstance(t, TipoFuncion):
            for p in t.parametros:
                if isinstance(p, TipoPuntero) and isinstance(p.base, TipoArreglo):
                    self.resolver_tipo(p.base, n, global_, contexto)
        return t

    # ================================================================ recorrido
    def analizar(self, programa: Nodo) -> None:
        for d in programa.declaraciones:
            if d.clase == "Funcion" and not d.archivo:
                self.funciones_posteriores.setdefault(d.nombre, d)
        for d in programa.declaraciones:
            self.sentencia(d)

        principal = self.tabla.global_.simbolos.get("main")
        usuario = [d for d in programa.declaraciones if not d.archivo]
        if usuario and (principal is None or not principal.definido):
            self.diag.nota(FASE, "El programa no define la función «main»; se analiza como un "
                           "módulo independiente", 1, 1)
        for s in self.tabla.global_.simbolos.values():
            if s.categoria == "función" and s.almacenamiento == "static" and not s.lecturas \
                    and s.definido and not s.archivo:
                self.diag.advertencia(FASE, f"La función estática «{s.nombre}» está definida pero "
                                      f"nunca se usa", s.linea, s.columna)
            if s.categoria == "función" and not s.definido and s.lecturas and not s.archivo \
                    and not s.implicito:
                self.diag.advertencia(FASE, f"La función «{s.nombre}» se declara y se usa, pero "
                                      f"no se define en este archivo", s.linea, s.columna,
                                      "El enlazador fallará si no se define en otro módulo.")

    def sentencia(self, n: Nodo) -> None:
        metodo = getattr(self, "s_" + n.clase, None)
        if metodo is None:
            self.expr(n)
        else:
            metodo(n)

    # ---------------------------------------------------------------- declaraciones
    def s_Declaracion(self, n: Nodo) -> None:
        for d in n.definiciones or []:
            self.sentencia(d)
        for d in n.declaradores or []:
            self.sentencia(d)

    def s_DefinicionStruct(self, n: Nodo) -> None:
        t: TipoStruct = n.tipo_decl
        vistos: dict[str, Nodo] = {}
        for m in n.miembros:
            if m.clase == "DefinicionStruct":
                self.sentencia(m)
                continue
            if m.clase == "DefinicionEnum":
                self.sentencia(m)
                continue
            mt = self.resolver_tipo(m.tipo_decl, m, contexto=f"del miembro «{m.nombre}» ")
            if m.nombre in vistos:
                self.error(m, f"Miembro «{m.nombre}» duplicado en «{t}»")
            if m.nombre:
                vistos[m.nombre] = m
            if mt.sin_calificar().es_void:
                self.error(m, f"El miembro «{m.nombre}» no puede ser de tipo void")
            elif mt.es_funcion:
                self.error(m, f"El miembro «{m.nombre}» no puede ser una función",
                           "Use un puntero a función.")
            elif isinstance(mt, TipoStruct) and not mt.completo:
                self.error(m, f"El miembro «{m.nombre}» tiene un tipo incompleto «{mt}»",
                           "Una estructura no puede contenerse a sí misma; use un puntero.")
            elif isinstance(mt, TipoArreglo) and mt.tamano is None and m is not n.miembros[-1]:
                self.error(m, f"El miembro «{m.nombre}» es un arreglo sin tamaño")
            if m.get("bits") is not None:
                self.expr(m.bits)
        calcular_disposicion(t)
        if t.etiqueta and not n.archivo:
            nombre = f"{t.palabra} {t.etiqueta}"
            s = self.declarar(n, nombre, "estructura" if not t.es_union else "unión", t)
            s.definido = True
        if not n.archivo:
            self.estructuras.append(t)

    def s_DefinicionEnum(self, n: Nodo) -> None:
        t: TipoEnum = n.tipo_decl
        siguiente = 0
        for e in n.enumeradores:
            if e.valor is not None:
                self.expr(e.valor)
                v = e.valor.valor_constante
                if not isinstance(v, int):
                    self.error(e, f"El valor de «{e.nombre}» debe ser una constante entera")
                    v = siguiente
                siguiente = v
            s = self.declarar(e, e.nombre, "constante de enumeración", t)
            s.valor = siguiente
            s.inicializado = True
            s.definido = True
            siguiente += 1
        if t.etiqueta and not n.archivo:
            self.declarar(n, f"enum {t.etiqueta}", "enumeración", t).definido = True

    def s_Typedef(self, n: Nodo) -> None:
        t = self.resolver_tipo(n.tipo_decl, n, self.tabla.actual.nivel == 0)
        s = self.declarar(n, n.nombre, "tipo (typedef)", t)
        s.definido = True

    def s_Variable(self, n: Nodo) -> None:
        global_ = self.tabla.actual.nivel == 0
        almacen = n.get("almacenamiento")
        t = self.resolver_tipo(n.tipo_decl, n, global_ or almacen == "static",
                               f"«{n.nombre}» ")
        if t.es_funcion:
            s = self.declarar(n, n.nombre, "función", t, almacen)
            if s not in self.funciones:
                self.funciones.append(s)
            if n.inicializador is not None:
                self.error(n, f"La función «{n.nombre}» no puede tener inicializador")
            return

        sin_calificar = t.sin_calificar()
        if sin_calificar.es_void:
            self.error(n, f"La variable «{n.nombre}» no puede ser de tipo void",
                       "void solo se usa como tipo de retorno o en punteros (void *).")
            t = ERROR
        elif isinstance(sin_calificar, TipoStruct) and not sin_calificar.completo and almacen != "extern":
            self.error(n, f"La variable «{n.nombre}» tiene un tipo incompleto «{sin_calificar}»",
                       "Defina la estructura antes de declarar variables de ese tipo.")

        s = self.declarar(n, n.nombre, "variable", t, almacen)
        n.simbolo = s
        if global_ or almacen in ("static", "extern"):
            s.inicializado = True    # las variables estáticas se inicializan en cero
        if n.inicializador is not None:
            if almacen == "extern" and not global_:
                self.error(n, f"Una declaración «extern» local no puede inicializarse")
            self.inicializador(t, n.inicializador, n, global_ or almacen == "static")
            s.inicializado = True
            s.definido = True
        if isinstance(t, TipoArreglo) and t.tamano is None and t.expr_tamano is None \
                and n.inicializador is None and almacen != "extern" and not global_:
            self.error(n, f"El arreglo «{n.nombre}» no tiene tamaño",
                       "Indique el tamaño entre corchetes o proporcione una lista de inicializadores.")
        if s.desplazamiento is None and almacen != "extern":
            self._reservar_memoria(s)

    def inicializador(self, t: Tipo, init: Nodo, n: Nodo, estatico: bool) -> None:
        tsc = t.sin_calificar()
        if init.clase == "ListaInicializadores":
            def indice(e: Nodo):
                self.expr(e)
                v = e.valor_constante
                return v if isinstance(v, int) else None

            def tipo_de(e: Nodo):
                return self.expr(e) if e.tipo is None else e.tipo

            aplanador = Aplanador(tipo_de, indice)
            hojas = aplanador.aplanar(t, init)
            for nodo, severidad, mensaje in aplanador.avisos:
                (self.error if severidad == "error" else self.aviso)(nodo, mensaje)
            for _, st, e in hojas:
                self._inicializar_hoja(st, e, n, estatico)
            return
        if isinstance(tsc, TipoArreglo):
            if init.clase == "Cadena" and es_arreglo_de_char(tsc):
                self._inicializar_hoja(tsc, init, n, estatico)
                return
            self.expr(init)
            self.error(init, f"Un arreglo debe inicializarse con una lista entre llaves {{ … }}")
            return
        self._inicializar_hoja(t, init, n, estatico)

    def _inicializar_hoja(self, t: Tipo, e: Nodo, n: Nodo, estatico: bool) -> None:
        tsc = t.sin_calificar()
        if e.clase == "Cadena" and es_arreglo_de_char(tsc):
            self.expr(e)
            largo = len(e.valor) + 1
            if tsc.tamano is None:
                tsc.tamano = largo
            elif largo - 1 > tsc.tamano:
                self.aviso(e, f"La cadena de {largo - 1} caracteres no cabe en el arreglo "
                              f"«{n.nombre}» de {tsc.tamano} elementos")
            elif largo > tsc.tamano:
                self.nota(e, f"La cadena llena el arreglo «{n.nombre}» sin espacio para el "
                             f"carácter nulo final '\\0'")
            return
        if e.tipo is None:
            self.expr(e)
        self.verificar_asignacion(t, e, f"al inicializar «{n.nombre}»")
        if estatico and not self._es_constante_de_direccion(e):
            self.error(e, f"El inicializador de la variable global o estática «{n.nombre}» debe "
                          f"ser una expresión constante",
                       "Asigne el valor dentro de una función (por ejemplo, al inicio de main).")

    def _es_constante_de_direccion(self, e: Nodo) -> bool:
        if e.valor_constante is not None:
            return True
        if e.clase == "Cadena":
            return True
        if e.clase == "Unaria" and e.op == "&":
            return True
        if e.clase == "Identificador" and e.tipo is not None and (e.tipo.es_arreglo or e.tipo.es_funcion):
            return True
        if e.clase == "Conversion":
            return self._es_constante_de_direccion(e.expresion)
        if e.clase == "Binaria" and e.op in ("+", "-"):
            return self._es_constante_de_direccion(e.izquierdo) and self._es_constante_de_direccion(e.derecho)
        if e.clase == "Sizeof":
            return True
        return False

    # ---------------------------------------------------------------- funciones
    def s_Funcion(self, n: Nodo) -> None:
        tf: TipoFuncion = self.resolver_tipo(n.tipo_funcion, n)
        s = self.declarar(n, n.nombre, "función", tf, n.get("almacenamiento"))
        if s.definido and not n.archivo:
            self.error(n, f"Redefinición de la función «{n.nombre}» (definida en la línea {s.linea})")
        s.definido = True
        s.linea, s.columna = n.linea, n.columna
        n.simbolo = s
        if s not in self.funciones:
            self.funciones.append(s)

        if n.nombre == "main":
            ret = tf.retorno.sin_calificar()
            if not (isinstance(ret, TipoBasico) and ret.nombre == "int" and not ret.sin_signo):
                self.aviso(n, f"«main» debería devolver int (devuelve {tf.retorno})",
                           "El estándar de C define «int main(void)» o «int main(int argc, char *argv[])».")
            if len(tf.parametros) not in (0, 2, 3):
                self.aviso(n, "«main» debería recibir 0 o 2 parámetros (argc, argv)")

        if isinstance(tf.retorno, TipoArreglo):
            self.error(n, f"La función «{n.nombre}» no puede devolver un arreglo")
        if isinstance(tf.retorno.sin_calificar(), TipoStruct) and not tf.retorno.sin_calificar().completo:
            self.error(n, f"La función «{n.nombre}» devuelve un tipo incompleto «{tf.retorno}»")

        anterior = (self.funcion, self.retorno, self.etiquetas, self.gotos)
        self.funcion = s
        self.retorno = tf.retorno
        self.etiquetas = {}
        self.gotos = []
        self.no_declarados = set()
        ambito = self.tabla.entrar(f"{n.nombre}", n.linea, n.nombre)
        self.tabla.marco_actual = ambito

        for p in n.parametros:
            if not p.nombre:
                if not (tf.sin_prototipo or (p.tipo_decl.es_void)):
                    self.error(p, f"Falta el nombre de un parámetro en la definición de «{n.nombre}»")
                continue
            pt = self.resolver_tipo(p.tipo_decl, p)
            if pt.sin_calificar().es_void:
                self.error(p, f"El parámetro «{p.nombre}» no puede ser de tipo void")
            ps = self.declarar(p, p.nombre, "parámetro", pt)
            ps.inicializado = True
            p.simbolo = ps
            self._reservar_memoria(ps)

        self.s_Bloque(n.cuerpo, nuevo_ambito=False)

        for g in self.gotos:
            if g.etiqueta not in self.etiquetas:
                self.error(g, f"La etiqueta «{g.etiqueta}» usada en goto no está definida en «{n.nombre}»")
        ret = tf.retorno.sin_calificar()
        if not ret.es_void and not ret.es_error and n.nombre != "main" \
                and not self.siempre_retorna(n.cuerpo):
            self.aviso(n, f"La función «{n.nombre}» devuelve {tf.retorno}, pero puede llegar al final "
                          f"sin ejecutar «return»",
                       "Agregue un return al final o en todas las ramas.")
        self._revisar_no_usadas(ambito)
        self.tabla.salir()
        self.tabla.marco_actual = None
        self.funcion, self.retorno, self.etiquetas, self.gotos = anterior

    def _revisar_no_usadas(self, ambito: Ambito) -> None:
        if self.parcial:
            return
        for a in self.tabla.ambitos:
            actual: Optional[Ambito] = a
            pertenece = False
            while actual is not None:
                if actual is ambito:
                    pertenece = True
                    break
                actual = actual.padre
            if not pertenece:
                continue
            for s in a.simbolos.values():
                if s.categoria != "variable" or s.archivo or s.almacenamiento == "extern":
                    continue
                if not s.lecturas and not s.direccion_tomada:
                    if s.escrituras == 0:
                        self.diag.advertencia(FASE, f"La variable «{s.nombre}» se declara pero nunca "
                                              f"se utiliza", s.linea, s.columna)
                    else:
                        self.diag.advertencia(FASE, f"A la variable «{s.nombre}» se le asigna un valor "
                                              f"que nunca se utiliza", s.linea, s.columna)

    def siempre_retorna(self, n: Optional[Nodo]) -> bool:
        if n is None:
            return False
        c = n.clase
        if c == "Return":
            return True
        if c == "Bloque":
            return any(self.siempre_retorna(s) for s in n.sentencias)
        if c == "If":
            return n.sino is not None and self.siempre_retorna(n.entonces) and self.siempre_retorna(n.sino)
        if c in ("While", "For"):
            cond = n.condicion
            infinito = cond is None or (cond.valor_constante not in (None, 0))
            return infinito and not self._contiene_break(n.cuerpo)
        if c == "DoWhile":
            if self.siempre_retorna(n.cuerpo):
                return True
            infinito = n.condicion.valor_constante not in (None, 0)
            return infinito and not self._contiene_break(n.cuerpo)
        if c in ("Etiqueta", "Case", "Default"):
            return self.siempre_retorna(n.sentencia)
        if c == "Switch":
            cuerpo = n.cuerpo
            if cuerpo.clase != "Bloque" or not self._tiene_default(cuerpo) or self._contiene_break(cuerpo):
                return False
            return bool(cuerpo.sentencias) and self.siempre_retorna(cuerpo.sentencias[-1])
        if c == "SentenciaExpresion":
            e = n.expresion
            return e.clase == "Llamada" and e.funcion.clase == "Identificador" \
                and e.funcion.nombre in ("exit", "abort")
        if c == "Goto":
            return True
        return False

    def _contiene_break(self, n: Optional[Nodo]) -> bool:
        """¿Hay un break que salga de este ciclo/switch (no de uno anidado)?"""
        if n is None:
            return False
        if n.clase == "Break":
            return True
        if n.clase in ("While", "For", "DoWhile", "Switch"):
            return False
        return any(self._contiene_break(h) for h in n.hijos()
                   if h.clase not in ("Binaria", "Llamada", "Asignacion"))

    def _tiene_default(self, n: Nodo) -> bool:
        if n.clase == "Default":
            return True
        if n.clase == "Switch":
            return False
        return any(self._tiene_default(h) for h in n.hijos())

    # ---------------------------------------------------------------- sentencias
    def s_Bloque(self, n: Nodo, nuevo_ambito: bool = True) -> None:
        if nuevo_ambito:
            padre = self.funcion.nombre if self.funcion else "global"
            self.tabla.entrar(f"{padre} › bloque (l. {n.linea})", n.linea)
        terminado = False
        avisado = False
        for s in n.sentencias:
            if terminado and not avisado and s.clase not in ("Etiqueta", "Case", "Default", "Vacia",
                                                             "Declaracion"):
                self.aviso(s, "Código inalcanzable: esta sentencia nunca se ejecuta",
                           "Está después de un return, break, continue o goto.")
                avisado = True
            if s.clase in ("Etiqueta", "Case", "Default"):
                terminado = False
            self.sentencia(s)
            if s.clase in ("Return", "Goto") or (s.clase == "Break" and self.profundidad_break) \
                    or (s.clase == "Continue" and self.profundidad_continue):
                terminado = True
        if nuevo_ambito:
            self.tabla.salir()

    def s_SentenciaExpresion(self, n: Nodo) -> None:
        e = n.expresion
        self.expr(e)
        if e.clase == "Binaria" and e.op in ("==", "!=", "<", ">", "<=", ">="):
            sug = "¿Quiso asignar con «=»?" if e.op == "==" else ""
            self.aviso(e, f"El resultado de la comparación «{e.op}» no se utiliza", sug)
        elif e.clase in ("Binaria", "Identificador", "Constante") and e.tipo is not None \
                and not e.tipo.es_error:
            self.aviso(e, "La expresión no tiene efecto: su resultado no se utiliza")

    def s_Vacia(self, n: Nodo) -> None:
        pass

    def verificar_condicion(self, cond: Nodo, palabra: str) -> None:
        t = self.valor(cond)
        if not t.es_escalar:
            self.error(cond, f"La condición de «{palabra}» debe ser de tipo escalar (número o "
                             f"puntero); se recibió «{t}»")
        if cond.clase == "Asignacion" and cond.op == "=":
            self.aviso(cond, f"Se usa una asignación como condición de «{palabra}»",
                       "Si quería comparar, use «==». Si es intencional, enciérrela en paréntesis "
                       "adicionales.")

    def s_If(self, n: Nodo) -> None:
        self.verificar_condicion(n.condicion, "if")
        self.sentencia(n.entonces)
        if n.sino is not None:
            self.sentencia(n.sino)

    def _ciclo(self, cuerpo: Nodo) -> None:
        self.profundidad_break += 1
        self.profundidad_continue += 1
        self.sentencia(cuerpo)
        self.profundidad_break -= 1
        self.profundidad_continue -= 1

    def s_While(self, n: Nodo) -> None:
        self.verificar_condicion(n.condicion, "while")
        self._ciclo(n.cuerpo)

    def s_DoWhile(self, n: Nodo) -> None:
        self._ciclo(n.cuerpo)
        self.verificar_condicion(n.condicion, "do-while")

    def s_For(self, n: Nodo) -> None:
        padre = self.funcion.nombre if self.funcion else "global"
        self.tabla.entrar(f"{padre} › for (l. {n.linea})", n.linea)
        if n.inicio is not None:
            self.sentencia(n.inicio)
        if n.condicion is not None:
            self.verificar_condicion(n.condicion, "for")
        if n.incremento is not None:
            self.expr(n.incremento)
        self._ciclo(n.cuerpo)
        self.tabla.salir()

    def s_Switch(self, n: Nodo) -> None:
        t = self.valor(n.expresion)
        if not t.es_entero:
            self.error(n.expresion, f"La expresión de «switch» debe ser entera; se recibió «{t}»",
                       "Para comparar reales o cadenas use una cadena de if-else.")
        self.switches.append({"valores": {}, "default": None})
        self.profundidad_break += 1
        self.sentencia(n.cuerpo)
        self.profundidad_break -= 1
        self.switches.pop()

    def s_Case(self, n: Nodo) -> None:
        self.expr(n.valor)
        if not self.switches:
            self.error(n, "Etiqueta «case» fuera de un «switch»")
        else:
            v = n.valor.valor_constante
            if not isinstance(v, int):
                self.error(n.valor, "El valor de «case» debe ser una expresión constante entera",
                           "No se pueden usar variables ni cadenas en un case.")
            else:
                vistos = self.switches[-1]["valores"]
                if v in vistos:
                    self.error(n, f"Valor de «case» duplicado: {v} (ya se usó en la línea {vistos[v]})")
                else:
                    vistos[v] = n.linea
        self.sentencia(n.sentencia)

    def s_Default(self, n: Nodo) -> None:
        if not self.switches:
            self.error(n, "Etiqueta «default» fuera de un «switch»")
        else:
            previo = self.switches[-1]["default"]
            if previo is not None:
                self.error(n, f"Más de una etiqueta «default» en el mismo switch (la primera está en "
                              f"la línea {previo})")
            else:
                self.switches[-1]["default"] = n.linea
        self.sentencia(n.sentencia)

    def s_Break(self, n: Nodo) -> None:
        if self.profundidad_break == 0:
            self.error(n, "«break» fuera de un ciclo o de un switch")

    def s_Continue(self, n: Nodo) -> None:
        if self.profundidad_continue == 0:
            self.error(n, "«continue» fuera de un ciclo")

    def s_Return(self, n: Nodo) -> None:
        nombre = self.funcion.nombre if self.funcion else ""
        ret = self.retorno.sin_calificar()
        if n.valor is not None:
            t = self.valor(n.valor)
            if ret.es_void:
                if not t.es_void:
                    self.error(n, f"La función «{nombre}» es void y no debe devolver un valor",
                               "Quite el valor del return o cambie el tipo de retorno de la función.")
            else:
                self.verificar_asignacion(self.retorno, n.valor, f"en el return de «{nombre}»")
        elif not ret.es_void and not ret.es_error:
            self.aviso(n, f"«return» sin valor en la función «{nombre}», que devuelve {self.retorno}")

    def s_Goto(self, n: Nodo) -> None:
        self.gotos.append(n)

    def s_Etiqueta(self, n: Nodo) -> None:
        if n.nombre in self.etiquetas:
            self.error(n, f"La etiqueta «{n.nombre}» ya está definida en la línea {self.etiquetas[n.nombre]}")
        else:
            self.etiquetas[n.nombre] = n.linea
        self.sentencia(n.sentencia)

    def s_Funcion_anidada(self, n):  # pragma: no cover - el parser ya lo impide
        self.error(n, "No se permiten funciones anidadas")

    # ================================================================ expresiones
    def valor(self, n: Nodo) -> Tipo:
        """Tipo de la expresión usada como valor (arreglos y funciones decaen a punteros)."""
        return decaer(self.expr(n))

    def expr(self, n: Nodo, escritura: bool = False) -> Tipo:
        metodo = getattr(self, "e_" + n.clase, None)
        if metodo is None:
            if n.clase in ("Declaracion", "Variable"):
                self.sentencia(n)
                return VOID
            t = ERROR
        elif n.clase == "Identificador":
            t = metodo(n, escritura)
        else:
            t = metodo(n)
        n.tipo = t
        return t

    def e_Constante(self, n: Nodo) -> Tipo:
        if n.categoria == Cat.REAL:
            n.valor_constante = n.valor
            return {"f": FLOAT, "l": TipoBasico("long double")}.get(n.sufijo, DOUBLE)
        if n.categoria == Cat.CARACTER:
            n.valor_constante = n.valor
            return INT
        v = n.valor if isinstance(n.valor, int) else 0
        n.valor_constante = v
        suf = n.sufijo or ""
        sin_signo = "u" in suf
        if "ll" in suf:
            return TipoBasico("long long", sin_signo)
        if "l" in suf:
            return ULONG if sin_signo else LONG
        if v > 0x7FFFFFFF:
            if sin_signo or (v <= 0xFFFFFFFF and n.texto[:2].lower() in ("0x",)):
                return UINT if v <= 0xFFFFFFFF else ULONG
            return LONG
        return UINT if sin_signo else INT

    def e_Cadena(self, n: Nodo) -> Tipo:
        n.es_lvalue = True
        return TipoArreglo(CHAR, len(n.valor) + 1)

    def e_Identificador(self, n: Nodo, escritura: bool = False) -> Tipo:
        s = self.buscar(n.nombre)
        if s is None:
            if n.nombre not in self.no_declarados:
                self.no_declarados.add(n.nombre)
                self.error(n, f"«{n.nombre}» no ha sido declarado", self._sugerencia_no_declarado(n.nombre))
            return ERROR
        n.simbolo = s
        if s.categoria in ("tipo (typedef)",):
            self.error(n, f"«{n.nombre}» es un nombre de tipo, no un valor")
            return ERROR
        if s.categoria == "constante de enumeración":
            n.valor_constante = s.valor
            s.lecturas.append(n.linea)
            return INT
        if escritura:
            s.escrituras += 1
        else:
            s.lecturas.append(n.linea)
            if s.categoria == "variable" and not s.inicializado and not s.aviso_no_inicializado \
                    and s.tipo.es_escalar and not s.es_global and not s.direccion_tomada:
                s.aviso_no_inicializado = True
                self.aviso(n, f"La variable «{n.nombre}» puede usarse sin haber sido inicializada",
                           f"Asigne un valor inicial a «{n.nombre}» al declararla.")
        n.es_lvalue = s.categoria in ("variable", "parámetro")
        return s.tipo

    def _sugerencia_no_declarado(self, nombre: str) -> str:
        if nombre in FUNCION_A_ENCABEZADO:
            return f"«{nombre}» se declara en <{FUNCION_A_ENCABEZADO[nombre]}>; agregue " \
                   f"#include <{FUNCION_A_ENCABEZADO[nombre]}>."
        if nombre in MACRO_A_ENCABEZADO:
            return f"«{nombre}» se define en <{MACRO_A_ENCABEZADO[nombre]}>; agregue " \
                   f"#include <{MACRO_A_ENCABEZADO[nombre]}>."
        parecidos = difflib.get_close_matches(nombre, self.tabla.visibles(), n=1, cutoff=0.7)
        if parecidos:
            return f"¿Quiso decir «{parecidos[0]}»?"
        return "Declárelo antes de usarlo."

    # ---- operadores binarios
    def e_Binaria(self, n: Nodo) -> Tipo:
        op = n.op
        a = self.valor(n.izquierdo)
        b = self.valor(n.derecho)
        if a.es_error or b.es_error:
            return ERROR
        va, vb = n.izquierdo.valor_constante, n.derecho.valor_constante

        def invalido(detalle: str = "") -> Tipo:
            self.error(n, f"Operandos no válidos para «{op}»: «{a}» y «{b}»{detalle}")
            return ERROR

        if op in ("&&", "||"):
            if not a.es_escalar or not b.es_escalar:
                return invalido()
            res: Tipo = INT
        elif op in ("==", "!=", "<", ">", "<=", ">="):
            if a.es_aritmetico and b.es_aritmetico:
                pass
            elif a.es_puntero and b.es_puntero:
                if not (es_puntero_void(a) or es_puntero_void(b) or
                        compatibles(a.base.sin_calificar(), b.base.sin_calificar())):
                    self.aviso(n, f"Comparación entre punteros de tipos distintos («{a}» y «{b}»)")
            elif (a.es_puntero and b.es_entero) or (a.es_entero and b.es_puntero):
                cero = vb if a.es_puntero else va
                if cero != 0 or op not in ("==", "!="):
                    self.aviso(n, f"Comparación entre un puntero y un entero («{a}» y «{b}»)")
            else:
                return invalido()
            res = INT
        elif op in ("*", "/"):
            if not (a.es_aritmetico and b.es_aritmetico):
                return invalido()
            res = conversion_aritmetica(a, b)
            if op == "/" and vb == 0 and b.es_entero:
                self.aviso(n, "División entre cero")
        elif op == "%":
            if not (a.es_entero and b.es_entero):
                self.error(n, f"El operador «%» requiere operandos enteros; se recibió «{a}» y «{b}»",
                           "Para reales use la función fmod de <math.h>.")
                return ERROR
            res = conversion_aritmetica(a, b)
            if vb == 0:
                self.aviso(n, "Módulo entre cero")
        elif op == "+":
            if a.es_aritmetico and b.es_aritmetico:
                res = conversion_aritmetica(a, b)
            elif a.es_puntero and b.es_entero:
                res = a
            elif a.es_entero and b.es_puntero:
                res = b
            else:
                return invalido(" (no se pueden sumar dos punteros)" if a.es_puntero and b.es_puntero else "")
        elif op == "-":
            if a.es_aritmetico and b.es_aritmetico:
                res = conversion_aritmetica(a, b)
            elif a.es_puntero and b.es_entero:
                res = a
            elif a.es_puntero and b.es_puntero:
                if not compatibles(a.base.sin_calificar(), b.base.sin_calificar()):
                    return invalido(" (punteros a tipos distintos)")
                res = LONG
            else:
                return invalido()
        elif op in ("<<", ">>"):
            if not (a.es_entero and b.es_entero):
                return invalido(" (los desplazamientos requieren enteros)")
            res = promover(a)
            if isinstance(vb, int) and (vb < 0 or vb >= (tamano_de(res) or 4) * 8):
                self.aviso(n, f"Desplazamiento de {vb} bits fuera del rango del tipo «{res}»")
        elif op in ("&", "|", "^"):
            if not (a.es_entero and b.es_entero):
                return invalido(" (los operadores de bits requieren enteros)")
            res = conversion_aritmetica(a, b)
        else:
            return invalido()

        if va is not None and vb is not None:
            tipo_op = conversion_aritmetica(a, b) if (a.es_aritmetico and b.es_aritmetico) else res
            n.valor_constante = plegar_binaria(op, va, vb, tipo_op)
        elif op == "&&" and va == 0:
            n.valor_constante = 0
        elif op == "||" and va not in (None, 0):
            n.valor_constante = 1
        return res

    # ---- operadores unarios
    def e_Unaria(self, n: Nodo) -> Tipo:
        op = n.op
        if op == "&":
            operando = n.operando
            t = self.expr(operando, escritura=operando.clase == "Identificador")
            if t.es_error:
                return ERROR
            if operando.clase == "Identificador" and operando.simbolo is not None:
                s = operando.simbolo
                s.direccion_tomada = True
                s.inicializado = True
                s.lecturas.append(operando.linea)      # cuenta como uso en la tabla de símbolos
                if s.almacenamiento == "register":
                    self.error(n, f"No se puede obtener la dirección de «{s.nombre}», declarada register")
            if not (operando.es_lvalue or t.es_funcion or operando.clase == "Cadena"):
                self.error(n, "El operador «&» requiere un lvalue (una variable, elemento o miembro)",
                           "No se puede obtener la dirección de una constante o de un resultado temporal.")
                return ERROR
            return TipoPuntero(t)
        if op == "*":
            t = self.valor(n.operando)
            if t.es_error:
                return ERROR
            if not t.es_puntero:
                self.error(n, f"No se puede desreferenciar con «*» un valor de tipo «{t}» "
                              f"(no es un puntero)")
                return ERROR
            base = t.base
            if base.sin_calificar().es_void:
                self.error(n, "No se puede desreferenciar un puntero «void *»",
                           "Conviértalo primero a un puntero de tipo concreto.")
                return ERROR
            n.es_lvalue = not base.es_funcion
            return base
        if op in ("++", "--"):
            return self._incremento(n)
        t = self.valor(n.operando)
        if t.es_error:
            return ERROR
        v = n.operando.valor_constante
        if op in ("+", "-"):
            if not t.es_aritmetico:
                self.error(n, f"El operador unario «{op}» requiere un operando numérico; se recibió «{t}»")
                return ERROR
            res = promover(t)
            if v is not None:
                n.valor_constante = ajustar_entero(-v, res) if (op == "-" and isinstance(v, int)) else \
                    (-v if op == "-" else v)
            return res
        if op == "~":
            if not t.es_entero:
                self.error(n, f"El operador «~» requiere un entero; se recibió «{t}»")
                return ERROR
            res = promover(t)
            if isinstance(v, int):
                n.valor_constante = ajustar_entero(~v, res)
            return res
        if op == "!":
            if not t.es_escalar:
                self.error(n, f"El operador «!» requiere un valor escalar; se recibió «{t}»")
                return ERROR
            if v is not None:
                n.valor_constante = int(not v)
            return INT
        return ERROR

    def _incremento(self, n: Nodo) -> Tipo:
        operando = n.operando
        t = self.expr(operando)
        if t.es_error:
            return ERROR
        if operando.clase == "Identificador" and operando.simbolo is not None:
            operando.simbolo.escrituras += 1
        self._exigir_modificable(operando, t, f"el operador «{n.op}»")
        if not (t.es_aritmetico or t.es_puntero):
            self.error(n, f"El operador «{n.op}» requiere un número o un puntero; se recibió «{t}»")
            return ERROR
        return t.sin_calificar()

    def e_Postfija(self, n: Nodo) -> Tipo:
        return self._incremento(n)

    def _exigir_modificable(self, e: Nodo, t: Tipo, que: str) -> bool:
        if not e.es_lvalue:
            self.error(e, f"El operando de {que} no es modificable (no es un lvalue)",
                       "Solo se puede asignar a variables, elementos de arreglo, miembros o *punteros.")
            return False
        if t.es_arreglo:
            sug = "Para copiar cadenas use strcpy de <string.h>." if \
                isinstance(t.base, TipoBasico) and t.base.nombre == "char" else \
                "Copie los elementos uno por uno o use memcpy."
            self.error(e, f"No se puede asignar a un arreglo completo («{t}»)", sug)
            return False
        if t.const:
            nombre = f"«{e.nombre}» " if e.clase == "Identificador" else ""
            self.error(e, f"No se puede modificar {nombre}porque es de solo lectura (const)")
            return False
        if isinstance(t, TipoStruct) and t.completo and any(c.tipo.const for c in t.campos):
            self.error(e, f"No se puede asignar a «{t}» porque tiene miembros const")
            return False
        return True

    # ---- asignación
    def e_Asignacion(self, n: Nodo) -> Tipo:
        op = n.op
        destino = n.destino
        simple = op == "="
        if destino.clase == "Identificador":
            td = self.expr(destino, escritura=simple)
            if not simple and destino.simbolo is not None:
                destino.simbolo.escrituras += 1
        else:
            td = self.expr(destino)
        tv = self.valor(n.valor)
        if td.es_error or tv.es_error:
            if destino.clase == "Identificador" and destino.simbolo is not None:
                destino.simbolo.inicializado = True
            return ERROR
        if not self._exigir_modificable(destino, td, "la asignación"):
            if destino.clase == "Identificador" and destino.simbolo is not None:
                destino.simbolo.lecturas.append(destino.linea)   # evita avisos derivados de este error
            return ERROR
        if simple:
            self.verificar_asignacion(td, n.valor, "en la asignación")
        else:
            binop = op[:-1]
            a, b = decaer(td), tv
            ok = True
            if binop in ("+", "-") and a.es_puntero and b.es_entero:
                pass
            elif binop in ("%", "<<", ">>", "&", "|", "^"):
                ok = a.es_entero and b.es_entero
            else:
                ok = a.es_aritmetico and b.es_aritmetico
            if not ok:
                self.error(n, f"Operandos no válidos para «{op}»: «{td}» y «{tv}»")
                return ERROR
            if binop in ("/", "%") and n.valor.valor_constante == 0 and b.es_entero:
                self.aviso(n, "División entre cero")
        if destino.clase == "Identificador" and destino.simbolo is not None:
            destino.simbolo.inicializado = True
        return td.sin_calificar()

    def verificar_asignacion(self, destino: Tipo, valor: Nodo, contexto: str) -> None:
        tv = decaer(valor.tipo) if valor.tipo is not None else ERROR
        d = destino.sin_calificar()
        if d.es_error or tv.es_error:
            return
        if d.es_aritmetico and tv.es_aritmetico:
            if d.es_entero and tv.es_real and not (isinstance(d, TipoBasico) and d.nombre == "_Bool"):
                v = valor.valor_constante
                if not (isinstance(v, float) and v.is_integer()):
                    self.aviso(valor, f"Conversión implícita de «{tv}» a «{d}» {contexto}: se pierde "
                                      f"la parte decimal",
                               f"Si es intencional, use una conversión explícita: ({d}) …")
            return
        if d.es_puntero:
            if tv.es_puntero:
                if es_puntero_void(d) or es_puntero_void(tv):
                    return
                if not compatibles(d.base.sin_calificar(), tv.base.sin_calificar()):
                    self.aviso(valor, f"Tipos de puntero incompatibles {contexto}: se asigna «{tv}» "
                                      f"a «{destino}»")
                elif tv.base.const and not d.base.const:
                    self.aviso(valor, f"Se descarta el calificador const {contexto}")
                return
            if tv.es_entero:
                if valor.valor_constante == 0:
                    return
                self.aviso(valor, f"Se convierte un entero en puntero sin conversión explícita {contexto}")
                return
        if d.es_entero and tv.es_puntero:
            if isinstance(d, TipoBasico) and d.nombre == "_Bool":
                return
            self.aviso(valor, f"Se convierte un puntero en entero sin conversión explícita {contexto}")
            return
        if isinstance(d, (TipoStruct,)) or isinstance(tv, TipoStruct):
            if compatibles(d, tv.sin_calificar()):
                return
        if d.es_void:
            self.error(valor, f"No se puede usar un valor {contexto} de tipo void")
            return
        self.error(valor, f"Tipos incompatibles {contexto}: no se puede convertir «{valor.tipo}» "
                          f"en «{destino}»")

    # ---- llamadas
    def e_Llamada(self, n: Nodo) -> Tipo:
        f = n.funcion
        if f.clase == "Identificador" and self.buscar(f.nombre) is None:
            self._declaracion_implicita(f)
        tf = self.expr(f)
        args = n.argumentos
        tipos_args = [self.valor(a) for a in args]
        if tf.es_error:
            return ERROR
        tf = decaer(tf)
        if not (tf.es_puntero and tf.base.es_funcion):
            nombre = f"«{f.nombre}» " if f.clase == "Identificador" else ""
            self.error(n, f"La expresión {nombre}no es una función ni un puntero a función "
                          f"(es de tipo «{f.tipo}»)")
            return ERROR
        ft: TipoFuncion = tf.base
        nombre = f.nombre if f.clase == "Identificador" else "la función"
        if not ft.sin_prototipo:
            esperados = len(ft.parametros)
            if len(args) < esperados:
                self.error(n, f"Faltan argumentos en la llamada a «{nombre}»: se esperaban "
                              f"{esperados} y se recibieron {len(args)}",
                           f"Prototipo: {ft.declarar(nombre)}")
            elif len(args) > esperados and not ft.variadica:
                self.error(n, f"Demasiados argumentos en la llamada a «{nombre}»: se esperaban "
                              f"{esperados} y se recibieron {len(args)}",
                           f"Prototipo: {ft.declarar(nombre)}")
            for i, (p, a) in enumerate(zip(ft.parametros, args)):
                self.verificar_asignacion(p, a, f"en el argumento {i + 1} de «{nombre}»")
        if f.clase == "Identificador":
            if f.nombre in FAMILIA_PRINTF:
                self._verificar_formato(n, FAMILIA_PRINTF[f.nombre], es_scanf=False)
            elif f.nombre in FAMILIA_SCANF:
                self._verificar_formato(n, FAMILIA_SCANF[f.nombre], es_scanf=True)
            elif f.nombre == "gets":
                self.aviso(n, "«gets» es insegura y fue eliminada en C11",
                           "Use fgets(cadena, tamaño, stdin).")
        for t in tipos_args:
            if t.es_void:
                self.error(n, f"Se pasa un valor void como argumento de «{nombre}»")
        return ft.retorno

    def _declaracion_implicita(self, f: Nodo) -> None:
        nombre = f.nombre
        posterior = self.funciones_posteriores.get(nombre)
        if posterior is not None:
            self.aviso(f, f"La función «{nombre}» se usa antes de ser declarada (se define en la "
                          f"línea {posterior.linea})",
                       f"Agregue un prototipo antes de su primer uso: "
                       f"{posterior.tipo_funcion.declarar(nombre)};  (C99 no admite declaraciones implícitas)")
            s = Simbolo(nombre, "función", posterior.tipo_funcion, self.tabla.global_,
                        posterior.linea, posterior.columna)
            s.implicito = True
            s.nombre_ir = nombre
            self.tabla.agregar(s)
            return
        encabezado = FUNCION_A_ENCABEZADO.get(nombre)
        if encabezado:
            t = tipos_de_encabezado(encabezado).get(nombre)
            if t is not None:
                self.aviso(f, f"Se usa «{nombre}» sin incluir <{encabezado}>",
                           f"Agregue #include <{encabezado}> al inicio del archivo.")
                s = Simbolo(nombre, "función" if t.es_funcion else "variable", t, self.tabla.global_,
                            0, 0, f"<{encabezado}>")
                s.nombre_ir = nombre
                s.inicializado = True
                self.tabla.agregar(s)
                return
        if nombre not in self.no_declarados:
            self.no_declarados.add(nombre)
            self.error(f, f"La función «{nombre}» no ha sido declarada",
                       self._sugerencia_no_declarado(nombre))

    def _verificar_formato(self, n: Nodo, posicion: int, es_scanf: bool) -> None:
        args = n.argumentos
        if len(args) <= posicion or args[posicion].clase != "Cadena":
            return
        formato = args[posicion].valor
        variables = args[posicion + 1:]
        especificaciones = []
        for m in RE_FORMATO.finditer(formato):
            bandera, ancho, precision, longitud, conv = m.groups()
            if conv == "%":
                continue
            if not es_scanf:
                if ancho == "*":
                    especificaciones.append(("*", "", m.group(0)))
                if precision == "*":
                    especificaciones.append(("*", "", m.group(0)))
            elif bandera and "*" in (ancho or ""):
                continue
            if es_scanf and ancho == "*":
                continue   # %*d: se lee pero no se asigna
            especificaciones.append((conv, longitud or "", m.group(0)))
        funcion = n.funcion.nombre
        if len(especificaciones) != len(variables):
            self.aviso(n, f"El formato de «{funcion}» tiene {len(especificaciones)} especificador(es) de "
                          f"conversión, pero se pasan {len(variables)} argumento(s)",
                       "Cada %d, %f, %s… necesita exactamente un argumento.")
        for (conv, longitud, texto), a in zip(especificaciones, variables):
            t = decaer(a.tipo) if a.tipo is not None else ERROR
            if t.es_error:
                continue
            if es_scanf:
                self._verificar_scanf(a, t, conv, longitud, texto)
            else:
                self._verificar_printf(a, t, conv, longitud, texto)

    def _verificar_printf(self, a: Nodo, t: Tipo, conv: str, longitud: str, texto: str) -> None:
        if conv in "diouxXc*":
            if not t.es_entero:
                pista = " Use %f para reales." if t.es_real else ""
                self.aviso(a, f"«{texto}» espera un entero, pero el argumento es de tipo «{t}»",
                           pista.strip())
        elif conv in "eEfFgGaA":
            if not t.es_real:
                self.aviso(a, f"«{texto}» espera un real (double), pero el argumento es de tipo «{t}»",
                           "Use %d para enteros o convierta el valor: (double) x.")
        elif conv == "s":
            if not (t.es_puntero and isinstance(t.base.sin_calificar(), TipoBasico)
                    and t.base.sin_calificar().nombre == "char"):
                self.aviso(a, f"«{texto}» espera una cadena (char *), pero el argumento es de tipo «{t}»")
        elif conv == "p":
            if not t.es_puntero:
                self.aviso(a, f"«{texto}» espera un puntero, pero el argumento es de tipo «{t}»")

    def _verificar_scanf(self, a: Nodo, t: Tipo, conv: str, longitud: str, texto: str) -> None:
        if not t.es_puntero:
            nombre = a.nombre if a.clase == "Identificador" else "variable"
            self.aviso(a, f"«scanf» necesita la dirección de la variable para «{texto}», pero recibe "
                          f"un valor de tipo «{t}»", f"Use «&{nombre}».")
            return
        base = t.base.sin_calificar()
        if conv in "diouxX":
            if not base.es_entero:
                self.aviso(a, f"«{texto}» lee un entero, pero el destino es «{t}»")
        elif conv in "eEfFgGaA":
            if not base.es_real:
                self.aviso(a, f"«{texto}» lee un real, pero el destino es «{t}»")
            elif isinstance(base, TipoBasico):
                if base.nombre == "double" and longitud != "l":
                    self.aviso(a, f"Para leer un double con scanf use «%lf», no «{texto}»")
                elif base.nombre == "float" and longitud == "l":
                    self.aviso(a, f"«{texto}» lee un double, pero el destino es float; use «%f»")
        elif conv in "s[":
            if not (isinstance(base, TipoBasico) and base.nombre == "char"):
                self.aviso(a, f"«{texto}» lee una cadena, pero el destino es «{t}»")
        elif conv == "c":
            if not (isinstance(base, TipoBasico) and base.nombre == "char"):
                self.aviso(a, f"«{texto}» lee un carácter, pero el destino es «{t}»")

    # ---- acceso a elementos y miembros
    def e_Indice(self, n: Nodo) -> Tipo:
        ta_original = self.expr(n.arreglo)
        ta = decaer(ta_original)
        ti = self.valor(n.indice)
        if ta.es_error or ti.es_error:
            return ERROR
        if ta.es_puntero and ti.es_entero:
            base = ta.base
        elif ta.es_entero and ti.es_puntero:
            base = ti.base
        elif not (ta.es_puntero or ti.es_puntero):
            nombre = f"«{n.arreglo.nombre}» " if n.arreglo.clase == "Identificador" else ""
            self.error(n, f"El operador [ ] requiere un arreglo o un puntero; {nombre}es de tipo «{ta_original}»")
            return ERROR
        else:
            self.error(n.indice, f"El subíndice de un arreglo debe ser entero; se recibió «{ti}»")
            return ERROR
        if base.sin_calificar().es_void:
            self.error(n, "No se puede indexar un puntero «void *»")
            return ERROR
        idx = n.indice.valor_constante
        if isinstance(ta_original, TipoArreglo) and ta_original.tamano is not None and isinstance(idx, int):
            if idx < 0 or idx >= ta_original.tamano:
                nombre = f"«{n.arreglo.nombre}» " if n.arreglo.clase == "Identificador" else ""
                self.aviso(n, f"El índice {idx} está fuera de los límites del arreglo {nombre}"
                              f"(índices válidos: 0 a {ta_original.tamano - 1})")
        n.es_lvalue = True
        return base

    def e_AccesoMiembro(self, n: Nodo) -> Tipo:
        t = self.expr(n.objeto)
        if t.es_error:
            return ERROR
        if n.flecha:
            td = decaer(t)
            if not (td.es_puntero and isinstance(td.base.sin_calificar(), TipoStruct)):
                if isinstance(t.sin_calificar(), TipoStruct):
                    self.error(n, f"«->» se usa con punteros; para la estructura «{t}» use «.»",
                               f"Escriba «.{n.miembro}» en lugar de «->{n.miembro}».")
                else:
                    self.error(n, f"El operador «->» requiere un puntero a estructura; se recibió «{t}»")
                return ERROR
            s = td.base.sin_calificar()
            const = td.base.const
            n.es_lvalue = True
        else:
            s = t.sin_calificar()
            if not isinstance(s, TipoStruct):
                td = decaer(t)
                if td.es_puntero and isinstance(td.base.sin_calificar(), TipoStruct):
                    self.error(n, f"El operando es un puntero a estructura («{t}»); use «->» en lugar de «.»",
                               f"Escriba «->{n.miembro}» o «(*p).{n.miembro}».")
                else:
                    self.error(n, f"El operador «.» requiere una estructura o unión; se recibió «{t}»")
                return ERROR
            const = t.const
            n.es_lvalue = n.objeto.es_lvalue
        if not s.completo:
            self.error(n, f"Uso de la estructura incompleta «{s}»",
                       "Defina la estructura (con sus miembros) antes de usarla.")
            return ERROR
        campo = s.campo(n.miembro)
        if campo is None:
            nombres = [c.nombre for c in s.campos if c.nombre]
            parecido = difflib.get_close_matches(n.miembro, nombres, n=1, cutoff=0.6)
            sug = f"¿Quiso decir «{parecido[0]}»?" if parecido else \
                (f"Miembros disponibles: {', '.join(nombres)}." if nombres else "")
            self.error(n, f"«{s}» no tiene un miembro llamado «{n.miembro}»", sug)
            return ERROR
        n.poner("desplazamiento", campo.desplazamiento)
        return campo.tipo.calificado(const=const)

    # ---- otros
    def e_Ternaria(self, n: Nodo) -> Tipo:
        tc = self.valor(n.condicion)
        a = self.valor(n.si_verdadero)
        b = self.valor(n.si_falso)
        if tc.es_error or a.es_error or b.es_error:
            return ERROR
        if not tc.es_escalar:
            self.error(n.condicion, f"La condición del operador «? :» debe ser escalar; se recibió «{tc}»")
        vc = n.condicion.valor_constante
        if vc is not None:
            elegido = n.si_verdadero if vc else n.si_falso
            n.valor_constante = elegido.valor_constante
        if a.es_aritmetico and b.es_aritmetico:
            return conversion_aritmetica(a, b)
        if a.es_void and b.es_void:
            return VOID
        if a.es_puntero and b.es_puntero:
            if es_puntero_void(a):
                return a
            if es_puntero_void(b):
                return b
            if not compatibles(a.base.sin_calificar(), b.base.sin_calificar()):
                self.aviso(n, f"Tipos de puntero distintos en el operador «? :» («{a}» y «{b}»)")
            return a
        if a.es_puntero and b.es_entero and n.si_falso.valor_constante == 0:
            return a
        if b.es_puntero and a.es_entero and n.si_verdadero.valor_constante == 0:
            return b
        if isinstance(a.sin_calificar(), TipoStruct) and compatibles(a, b):
            return a.sin_calificar()
        self.error(n, f"Tipos incompatibles en las ramas del operador «? :»: «{a}» y «{b}»")
        return ERROR

    def e_Conversion(self, n: Nodo) -> Tipo:
        destino = self.resolver_tipo(n.tipo_destino, n)
        t = self.valor(n.expresion)
        if t.es_error:
            return ERROR
        d = destino.sin_calificar()
        if d.es_void:
            return VOID
        if isinstance(d, (TipoStruct, TipoArreglo)) or d.es_funcion:
            self.error(n, f"No se puede convertir a un tipo «{d}»; solo a tipos escalares o void")
            return ERROR
        if not t.es_escalar:
            self.error(n, f"No se puede convertir un valor de tipo «{t}» en «{d}»")
            return ERROR
        if (d.es_real and t.es_puntero) or (d.es_puntero and t.es_real):
            self.error(n, f"No se puede convertir entre «{t}» y «{d}» (puntero y real)")
            return ERROR
        v = n.expresion.valor_constante
        if v is not None and d.es_aritmetico:
            if d.es_entero:
                n.valor_constante = ajustar_entero(int(v), d)
            else:
                n.valor_constante = float(v)
        return destino

    def e_Sizeof(self, n: Nodo) -> Tipo:
        if n.tipo_operando is not None:
            t = self.resolver_tipo(n.tipo_operando, n)
        else:
            e = n.expresion
            t = self.expr(e)
            if e.clase == "Identificador" and e.simbolo is not None and e.simbolo.categoria == "parámetro" \
                    and t.es_puntero and not n.get("alineacion"):
                self.aviso(n, f"«sizeof({e.nombre})» devuelve el tamaño de un puntero ({tamano_de(t)} bytes), "
                              f"no el del arreglo original",
                           "Los arreglos se pasan a las funciones como punteros; envíe también su longitud.")
        if t.es_error:
            return SIZE_T
        if t.es_funcion:
            self.error(n, "No se puede aplicar sizeof a una función")
            return SIZE_T
        tam = tamano_de(t) if not n.get("alineacion") else alineacion_de(t)
        if tam is None:
            if not (isinstance(t, TipoArreglo) and t.expr_tamano is not None):
                self.error(n, f"sizeof aplicado al tipo incompleto «{t}»")
        else:
            n.valor_constante = tam
        return SIZE_T

    def e_Coma(self, n: Nodo) -> Tipo:
        t: Tipo = VOID
        for e in n.expresiones:
            t = self.valor(e)
        return t

    def e_ListaInicializadores(self, n: Nodo) -> Tipo:
        for e in n.elementos:
            self.expr(e)
        return ERROR

    def e_Designado(self, n: Nodo) -> Tipo:
        self.expr(n.valor)
        return ERROR

    def e_LiteralCompuesto(self, n: Nodo) -> Tipo:
        t = self.resolver_tipo(n.tipo_destino, n)
        self.inicializador(t, n.inicializador, Nodo("Variable", n.linea, n.columna, nombre="(literal)"),
                           False)
        n.es_lvalue = True
        return t


def analizar_semantica(programa: Nodo, diag: ColectorDiagnosticos,
                       encabezados: list[dict], parcial: bool = False) -> AnalizadorSemantico:
    a = AnalizadorSemantico(diag, encabezados, parcial)
    a.analizar(programa)
    return a
