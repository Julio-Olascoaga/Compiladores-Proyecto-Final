"""
Fase 4 · Generación de código intermedio.

Traduce el AST anotado a código de tres direcciones representado como
cuádruplas (operador, argumento 1, argumento 2, resultado), siguiendo la
notación de Aho, Lam, Sethi y Ullman («Compiladores: principios, técnicas y
herramientas», cap. 6):

    x = y op z        x = op y        x = y          x = (tipo) y
    goto L            if x goto L     ifFalse x goto L
    if x relop y goto L                ifFalse x relop y goto L
    param x           y = call p, n   return y
    x = y[i]          x[i] = y        x = &y         x = *y         *x = y

Decisiones de traducción:
* Las expresiones booleanas en condiciones se traducen con «código de saltos»
  (evaluación en cortocircuito de && y ||) y la técnica de «caída»
  (fall-through) para no generar saltos innecesarios.
* El acceso a arreglos y miembros de estructuras se calcula con
  desplazamientos en bytes: a[i] con int a[10] produce t = i * 4; x = a[t].
* Las conversiones implícitas entre enteros y reales que exige el análisis
  semántico se hacen explícitas: t = (double) i.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .arbol import Nodo
from .tipos import (Tipo, TipoBasico, TipoArreglo, TipoStruct, TipoPuntero, tamano_de,
                    nombre_corto, conversion_aritmetica, decaer, RANGO_ENTERO)
from .semantico import ajustar_entero
from .inicializadores import Aplanador, es_arreglo_de_char

OPERADORES_BINARIOS = {"+", "-", "*", "/", "%", "<<", ">>", "&", "|", "^",
                       "<", ">", "<=", ">=", "==", "!="}
RELACIONALES = {"<", ">", "<=", ">=", "==", "!="}
INVERSO = {"<": ">=", ">=": "<", ">": "<=", "<=": ">", "==": "!=", "!=": "=="}


SIMBOLO_OP = {"dir": "&", "menos": "-", "deref": "*", "deref=": "*=", "label": "etiqueta",
              "cast": "conv"}


@dataclass
class Cuadrupla:
    op: str
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    res: Optional[str] = None
    rel: str = ""           # operador relacional de los saltos condicionales
    linea: int = 0
    tipo: str = ""
    comentario: str = ""

    def texto(self) -> str:
        o, a, b, r = self.op, self.arg1, self.arg2, self.res
        if o == "label":
            return f"{r}:"
        if o == "func":
            return f"func {a}"
        if o == "endfunc":
            return f"endfunc"
        if o == "=":
            return f"{r} = {a}"
        if o in OPERADORES_BINARIOS:
            return f"{r} = {a} {o} {b}"
        if o == "menos":
            return f"{r} = -{a}"
        if o in ("!", "~"):
            return f"{r} = {o}{a}"
        if o == "cast":
            return f"{r} = ({b}) {a}"
        if o == "dir":
            return f"{r} = &{a}"
        if o == "deref":
            return f"{r} = *{a}"
        if o == "deref=":
            return f"*{r} = {a}"
        if o == "[]":
            return f"{r} = {a}[{b}]"
        if o == "[]=":
            return f"{r}[{a}] = {b}"
        if o == "goto":
            return f"goto {r}"
        if o in ("if", "ifFalse"):
            cond = f"{a} {self.rel} {b}" if self.rel else f"{a}"
            return f"{o} {cond} goto {r}"
        if o == "param":
            return f"param {a}"
        if o == "call":
            return f"{r} = call {a}, {b}" if r else f"call {a}, {b}"
        if o == "return":
            return f"return {a}" if a is not None else "return"
        return f"{o} {a or ''} {b or ''} {r or ''}".strip()

    def a_dict(self) -> dict:
        simbolo = SIMBOLO_OP.get(self.op, self.op)
        d = {"op": simbolo if not self.rel else f"{simbolo} {self.rel}",
             "arg1": self.arg1 or "", "arg2": self.arg2 or "", "res": self.res or "",
             "texto": self.texto(), "linea": self.linea}
        if self.tipo:
            d["tipo"] = self.tipo
        if self.comentario:
            d["comentario"] = self.comentario
        return d

    def copia(self) -> "Cuadrupla":
        return Cuadrupla(self.op, self.arg1, self.arg2, self.res, self.rel, self.linea,
                         self.tipo, self.comentario)


@dataclass
class FuncionIR:
    nombre: str
    instrucciones: list[Cuadrupla]
    temporales: set[str] = field(default_factory=set)
    seguras: set[str] = field(default_factory=set)   # temporales y locales escalares sin alias
    linea: int = 0
    parametros: list[str] = field(default_factory=list)
    variables: dict[str, tuple[int, bool]] = field(default_factory=dict)  # nombre → (bytes, ¿agregado?)


_RE_NUMERO = re.compile(r"^-?(\d+(\.\d*)?([eE][-+]?\d+)?|\.\d+([eE][-+]?\d+)?|inf|nan)$")


def es_constante(x: Optional[str]) -> bool:
    return x is not None and bool(_RE_NUMERO.match(x))


def es_literal(x: Optional[str]) -> bool:
    return x is not None and (x.startswith('"') or x.startswith("L\"") or x.startswith("u"))


def es_variable(x: Optional[str]) -> bool:
    return x is not None and not es_constante(x) and not x.startswith('"') and not x.startswith("L\"") \
        and not x.startswith("u8\"")


def valor_de(x: str):
    if "." in x or "e" in x.lower() or x in ("inf", "nan", "-inf"):
        return float(x)
    return int(x)


def constante(v) -> str:
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v != v:
            return "nan"
        if v in (float("inf"), float("-inf")):
            return "inf" if v > 0 else "-inf"
        r = repr(v)
        return r
    return str(v)


# Descriptores de lvalue
@dataclass
class Var:
    nombre: str


@dataclass
class Indexado:
    base: str
    desplazamiento: str


@dataclass
class Deref:
    puntero: str


class GeneradorCodigo:
    def __init__(self, programa: Nodo, semantico):
        self.programa = programa
        self.sem = semantico
        self.funciones: list[FuncionIR] = []
        self.codigo: list[Cuadrupla] = []
        self.n_temp = 0
        self.n_etiqueta = 0
        self.temporales: set[str] = set()
        self.linea = 0
        self.pila_break: list[str] = []
        self.pila_continue: list[str] = []
        self.etiquetas_case: dict[int, str] = {}
        self.nombres_usuario = {s.nombre_ir for s in semantico.tabla.todos}
        self.etiquetas_usuario: dict[str, str] = {}
        self.retorno: Optional[Tipo] = None
        self.globales: dict[str, tuple[int, bool]] = {}
        for s in semantico.tabla.todos:
            if s.categoria == "variable" and (s.ambito.nivel == 0 or s.almacenamiento == "static") \
                    and not s.archivo:
                self.globales[s.nombre_ir] = _info_variable(s.tipo)

    # ================================================================ utilidades
    def emitir(self, op, arg1=None, arg2=None, res=None, rel="", tipo="", comentario="") -> Cuadrupla:
        q = Cuadrupla(op, arg1, arg2, res, rel, self.linea, tipo, comentario)
        self.codigo.append(q)
        return q

    def temp(self) -> str:
        while True:
            self.n_temp += 1
            nombre = f"t{self.n_temp}"
            if nombre not in self.nombres_usuario:
                break
        self.temporales.add(nombre)
        return nombre

    def nueva_etiqueta(self) -> str:
        self.n_etiqueta += 1
        return f"L{self.n_etiqueta}"

    def etiqueta(self, nombre: str) -> None:
        self.emitir("label", res=nombre)

    def etiqueta_usuario(self, nombre: str) -> str:
        if nombre not in self.etiquetas_usuario:
            self.etiquetas_usuario[nombre] = f"_{nombre}" if re.match(r"^L\d+$", nombre) else nombre
        return self.etiquetas_usuario[nombre]

    # ================================================================ programa
    def generar(self) -> list[FuncionIR]:
        # Inicialización de variables globales y estáticas
        self.codigo = []
        self.temporales = set()
        self.n_temp = 0
        for d in self.programa.declaraciones:
            if d.archivo or d.clase != "Declaracion":
                continue
            for v in d.declaradores:
                if v.clase == "Variable" and v.inicializador is not None and v.simbolo is not None \
                        and not v.tipo_decl.es_funcion:
                    self.linea = v.linea
                    self.inicializar(Var(v.simbolo.nombre_ir), v.simbolo.tipo, v.inicializador)
        self._estaticas_locales(self.programa)
        if self.codigo:
            self.funciones.append(FuncionIR("(globales)", self.codigo, set(self.temporales),
                                            set(self.temporales), 0))

        for d in self.programa.declaraciones:
            if d.clase == "Funcion" and not d.archivo:
                self.funcion(d)
        return self.funciones

    def _estaticas_locales(self, n: Nodo) -> None:
        for h in n.hijos():
            if h.clase == "Variable" and h.get("almacenamiento") == "static" and h.simbolo is not None \
                    and h.simbolo.ambito.nivel > 0 and h.inicializador is not None:
                self.linea = h.linea
                self.inicializar(Var(h.simbolo.nombre_ir), h.simbolo.tipo, h.inicializador)
            elif not h.archivo:
                self._estaticas_locales(h)

    def funcion(self, f: Nodo) -> None:
        self.codigo = []
        self.temporales = set()
        self.n_temp = 0
        self.etiquetas_usuario = {}
        self.linea = f.linea
        self.retorno = f.tipo_funcion.retorno
        self.emitir("func", f.nombre)
        self.sentencia(f.cuerpo)
        ultima = self.codigo[-1] if self.codigo else None
        self.linea = f.get("linea_fin", f.linea)
        if ultima is None or ultima.op != "return":
            if f.nombre == "main" and not self.retorno.sin_calificar().es_void:
                self.emitir("return", "0", comentario="return 0 implícito de main")
            elif self.retorno.sin_calificar().es_void:
                self.emitir("return")
            else:
                self.emitir("return", comentario="fin de la función sin return")
        self.emitir("endfunc")

        seguras = set(self.temporales)
        for s in self.sem.tabla.todos:
            if s.ambito.funcion == f.nombre and s.ambito.nivel > 0 and s.categoria in ("variable", "parámetro") \
                    and not s.direccion_tomada and s.tipo.es_escalar and not s.tipo.es_arreglo \
                    and s.almacenamiento not in ("static", "extern"):
                seguras.add(s.nombre_ir)
        parametros = [p.simbolo.nombre_ir for p in f.parametros if p.simbolo is not None]
        variables = {}
        for s in self.sem.tabla.todos:
            if s.ambito.funcion == f.nombre and s.ambito.nivel > 0 \
                    and s.categoria in ("variable", "parámetro") \
                    and s.almacenamiento not in ("static", "extern"):
                variables[s.nombre_ir] = _info_variable(s.tipo)
        self.funciones.append(FuncionIR(f.nombre, self.codigo, set(self.temporales), seguras, f.linea,
                                        parametros, variables))

    # ================================================================ sentencias
    def sentencia(self, n: Optional[Nodo]) -> None:
        if n is None:
            return
        self.linea = n.linea
        metodo = getattr(self, "s_" + n.clase, None)
        if metodo:
            metodo(n)
        else:
            self.gen(n, usado=False)

    def s_Bloque(self, n: Nodo) -> None:
        for s in n.sentencias:
            self.sentencia(s)

    def s_Declaracion(self, n: Nodo) -> None:
        for v in n.declaradores:
            if v.clase == "Variable" and v.inicializador is not None and v.simbolo is not None \
                    and v.get("almacenamiento") not in ("static", "extern") and not v.tipo_decl.es_funcion:
                self.linea = v.linea
                self.inicializar(Var(v.simbolo.nombre_ir), v.simbolo.tipo, v.inicializador)

    def inicializar(self, destino, tipo: Tipo, init: Nodo) -> None:
        t = tipo.sin_calificar()
        if init.clase == "ListaInicializadores":
            aplanador = Aplanador(lambda e: e.tipo,
                                  lambda e: e.valor_constante if isinstance(e.valor_constante, int) else None)
            hojas = aplanador.aplanar(t, init)
            total = tamano_de(t)
            for desp, st, e in hojas:
                self._inicializar_hoja(self.combinar(destino, constante(desp)), st, e)
            if hojas and total and len(hojas) and (t.es_arreglo or t.es_struct):
                ocupados = sum(tamano_de(st) or 0 for _, st, _ in hojas)
                if ocupados < total and self.codigo:
                    self.codigo[-1].comentario = "el resto del objeto se inicializa en 0"
            return
        self._inicializar_hoja(destino, t, init)

    def _inicializar_hoja(self, destino, t: Tipo, e: Nodo) -> None:
        t = t.sin_calificar()
        if e.clase == "Cadena" and es_arreglo_de_char(t):
            self.guardar(destino, self.e_Cadena(e), tamano_de(t) or len(e.valor) + 1)
            return
        v = self.gen(e)
        v = self.convertir(v, e.tipo, t)
        self.guardar_directo(destino, v, self._bloque(t))

    def s_SentenciaExpresion(self, n: Nodo) -> None:
        self.gen(n.expresion, usado=False)

    def s_Vacia(self, n: Nodo) -> None:
        pass

    def s_If(self, n: Nodo) -> None:
        fin = self.nueva_etiqueta()
        if n.sino is not None:
            falso = self.nueva_etiqueta()
            self.condicion(n.condicion, None, falso)
            self.sentencia(n.entonces)
            self.linea = n.linea
            self.emitir("goto", res=fin)
            self.etiqueta(falso)
            self.sentencia(n.sino)
        else:
            self.condicion(n.condicion, None, fin)
            self.sentencia(n.entonces)
        self.etiqueta(fin)

    def s_While(self, n: Nodo) -> None:
        inicio, fin = self.nueva_etiqueta(), self.nueva_etiqueta()
        self.etiqueta(inicio)
        self.condicion(n.condicion, None, fin)
        self.pila_break.append(fin)
        self.pila_continue.append(inicio)
        self.sentencia(n.cuerpo)
        self.pila_break.pop()
        self.pila_continue.pop()
        self.linea = n.linea
        self.emitir("goto", res=inicio)
        self.etiqueta(fin)

    def s_DoWhile(self, n: Nodo) -> None:
        inicio, continuar, fin = self.nueva_etiqueta(), self.nueva_etiqueta(), self.nueva_etiqueta()
        self.etiqueta(inicio)
        self.pila_break.append(fin)
        self.pila_continue.append(continuar)
        self.sentencia(n.cuerpo)
        self.pila_break.pop()
        self.pila_continue.pop()
        self.linea = n.condicion.linea
        self.etiqueta(continuar)
        self.condicion(n.condicion, inicio, None)
        self.etiqueta(fin)

    def s_For(self, n: Nodo) -> None:
        if n.inicio is not None:
            self.sentencia(n.inicio)
        prueba, continuar, fin = self.nueva_etiqueta(), self.nueva_etiqueta(), self.nueva_etiqueta()
        self.linea = n.linea
        self.etiqueta(prueba)
        if n.condicion is not None:
            self.condicion(n.condicion, None, fin)
        self.pila_break.append(fin)
        self.pila_continue.append(continuar)
        self.sentencia(n.cuerpo)
        self.pila_break.pop()
        self.pila_continue.pop()
        self.linea = n.linea
        self.etiqueta(continuar)
        if n.incremento is not None:
            self.gen(n.incremento, usado=False)
        self.emitir("goto", res=prueba)
        self.etiqueta(fin)

    def _recolectar_casos(self, n: Nodo, casos: list[Nodo]) -> None:
        for h in n.hijos():
            if h.clase in ("Case", "Default"):
                casos.append(h)
            if h.clase != "Switch" and h.clase not in ("Binaria", "Llamada"):
                self._recolectar_casos(h, casos)

    def s_Switch(self, n: Nodo) -> None:
        valor = self.gen(n.expresion)
        casos: list[Nodo] = []
        self._recolectar_casos(n.cuerpo, casos)
        fin = self.nueva_etiqueta()
        defecto = None
        for c in casos:
            etiqueta = self.nueva_etiqueta()
            self.etiquetas_case[id(c)] = etiqueta
            if c.clase == "Case":
                self.emitir("if", valor, constante(c.valor.valor_constante), etiqueta, rel="==")
            else:
                defecto = etiqueta
        self.emitir("goto", res=defecto or fin)
        self.pila_break.append(fin)
        self.sentencia(n.cuerpo)
        self.pila_break.pop()
        self.etiqueta(fin)

    def s_Case(self, n: Nodo) -> None:
        self.etiqueta(self.etiquetas_case.get(id(n), self.nueva_etiqueta()))
        self.sentencia(n.sentencia)

    def s_Default(self, n: Nodo) -> None:
        self.etiqueta(self.etiquetas_case.get(id(n), self.nueva_etiqueta()))
        self.sentencia(n.sentencia)

    def s_Break(self, n: Nodo) -> None:
        if self.pila_break:
            self.emitir("goto", res=self.pila_break[-1], comentario="break")

    def s_Continue(self, n: Nodo) -> None:
        if self.pila_continue:
            self.emitir("goto", res=self.pila_continue[-1], comentario="continue")

    def s_Return(self, n: Nodo) -> None:
        if n.valor is None:
            self.emitir("return")
            return
        v = self.gen(n.valor)
        if self.retorno is not None and not self.retorno.es_void:
            v = self.convertir(v, n.valor.tipo, self.retorno)
            self.emitir("return", v)
        else:
            self.emitir("return")

    def s_Goto(self, n: Nodo) -> None:
        self.emitir("goto", res=self.etiqueta_usuario(n.etiqueta))

    def s_Etiqueta(self, n: Nodo) -> None:
        self.etiqueta(self.etiqueta_usuario(n.nombre))
        self.sentencia(n.sentencia)

    def s_DefinicionStruct(self, n):
        pass

    def s_DefinicionEnum(self, n):
        pass

    def s_Typedef(self, n):
        pass

    def s_Variable(self, n):
        pass

    # ================================================================ condiciones (código de saltos)
    def condicion(self, e: Nodo, verdadero: Optional[str], falso: Optional[str]) -> None:
        """Genera saltos: a «verdadero» si e ≠ 0, a «falso» si e = 0. None = continuar (caída)."""
        vc = e.valor_constante
        if vc is not None and not self._efectos(e):
            if vc and verdadero:
                self.emitir("goto", res=verdadero, comentario="condición siempre verdadera")
            elif not vc and falso:
                self.emitir("goto", res=falso, comentario="condición siempre falsa")
            return
        if e.clase == "Binaria" and e.op == "&&":
            f1 = falso if falso is not None else self.nueva_etiqueta()
            self.condicion(e.izquierdo, None, f1)
            self.condicion(e.derecho, verdadero, falso)
            if falso is None:
                self.etiqueta(f1)
            return
        if e.clase == "Binaria" and e.op == "||":
            v1 = verdadero if verdadero is not None else self.nueva_etiqueta()
            self.condicion(e.izquierdo, v1, None)
            self.condicion(e.derecho, verdadero, falso)
            if verdadero is None:
                self.etiqueta(v1)
            return
        if e.clase == "Unaria" and e.op == "!":
            self.condicion(e.operando, falso, verdadero)
            return
        if e.clase == "Binaria" and e.op in RELACIONALES:
            a, b = self._operandos_relacionales(e)
            if verdadero and falso:
                self.emitir("if", a, b, verdadero, rel=e.op)
                self.emitir("goto", res=falso)
            elif verdadero:
                self.emitir("if", a, b, verdadero, rel=e.op)
            elif falso:
                self.emitir("ifFalse", a, b, falso, rel=e.op)
            return
        v = self.gen(e)
        if verdadero and falso:
            self.emitir("if", v, res=verdadero)
            self.emitir("goto", res=falso)
        elif verdadero:
            self.emitir("if", v, res=verdadero)
        elif falso:
            self.emitir("ifFalse", v, res=falso)

    def _operandos_relacionales(self, e: Nodo) -> tuple[str, str]:
        ta, tb = decaer(e.izquierdo.tipo), decaer(e.derecho.tipo)
        a = self.gen(e.izquierdo)
        b = self.gen(e.derecho)
        if ta.es_aritmetico and tb.es_aritmetico:
            comun = conversion_aritmetica(ta, tb)
            a = self.convertir(a, ta, comun)
            b = self.convertir(b, tb, comun)
        return a, b

    def _efectos(self, e: Nodo) -> bool:
        if e.clase in ("Asignacion", "Llamada", "Postfija") or (e.clase == "Unaria" and e.op in ("++", "--")):
            return True
        return any(self._efectos(h) for h in e.hijos())

    # ================================================================ expresiones
    def convertir(self, v: Optional[str], desde: Optional[Tipo], hacia: Optional[Tipo],
                  explicito: bool = False) -> Optional[str]:
        if v is None or desde is None or hacia is None:
            return v
        d, h = decaer(desde).sin_calificar(), hacia.sin_calificar()
        if not (d.es_aritmetico and h.es_aritmetico) or d.es_error or h.es_error:
            return v
        necesita = False
        if d.es_real != h.es_real:
            necesita = True
        elif d.es_real and h.es_real and getattr(d, "nombre", "") != getattr(h, "nombre", ""):
            necesita = True
        elif d.es_entero and h.es_entero:
            # Estrechamiento (int → char, long → short…) o conversión a _Bool.
            rd = RANGO_ENTERO.get(getattr(d, "nombre", "int"), 3)
            rh = RANGO_ENTERO.get(getattr(h, "nombre", "int"), 3)
            rd = max(rd, 3) if not explicito else rd
            necesita = rh < rd or rh == 0
        if not necesita:
            return v
        if es_constante(v):
            x = valor_de(v)
            if h.es_real:
                return constante(float(x))
            if h.es_entero:
                return constante(ajustar_entero(int(x), h))
        t = self.temp()
        self.emitir("cast", v, str(h), t, tipo=nombre_corto(h))
        return t

    def gen(self, e: Nodo, usado: bool = True) -> Optional[str]:
        """Genera el código de la expresión y devuelve el operando que contiene su valor."""
        vc = e.valor_constante
        if vc is not None and not self._efectos(e) and e.clase not in ("Cadena",):
            return constante(vc) if usado else None
        metodo = getattr(self, "e_" + e.clase, None)
        if metodo is None:
            return None
        if e.clase in ("Asignacion", "Postfija", "Unaria", "Llamada", "Ternaria", "Binaria", "Coma"):
            return metodo(e, usado)
        return metodo(e)

    def e_Constante(self, e: Nodo) -> str:
        return constante(e.valor)

    def e_Cadena(self, e: Nodo) -> str:
        return '"' + e.valor.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t") \
            .replace('"', '\\"') + '"'

    def e_Identificador(self, e: Nodo) -> str:
        s = e.simbolo
        if s is None:
            return e.nombre
        if s.categoria == "constante de enumeración":
            return constante(s.valor)
        if s.categoria == "función":
            return s.nombre_ir
        if e.tipo is not None and e.tipo.es_arreglo:
            t = self.temp()
            self.emitir("dir", s.nombre_ir, res=t, tipo="ptr", comentario=f"dirección de {s.nombre}")
            return t
        return s.nombre_ir

    def e_Binaria(self, e: Nodo, usado: bool = True) -> Optional[str]:
        op = e.op
        if op in ("&&", "||") or op in RELACIONALES:
            if not usado:
                if op in ("&&", "||"):
                    fin = self.nueva_etiqueta()
                    self.condicion(e, None, fin) if op == "&&" else self.condicion(e, fin, None)
                    self.etiqueta(fin)
                else:
                    self.gen(e.izquierdo, False)
                    self.gen(e.derecho, False)
                return None
            if op in RELACIONALES:
                a, b = self._operandos_relacionales(e)
                t = self.temp()
                self.emitir(op, a, b, t, tipo="int")
                return t
            t = self.temp()
            falso, fin = self.nueva_etiqueta(), self.nueva_etiqueta()
            self.condicion(e, None, falso)
            self.emitir("=", "1", res=t, tipo="int")
            self.emitir("goto", res=fin)
            self.etiqueta(falso)
            self.emitir("=", "0", res=t, tipo="int")
            self.etiqueta(fin)
            return t

        ta, tb = decaer(e.izquierdo.tipo), decaer(e.derecho.tipo)
        tr = e.tipo
        if op in ("+", "-") and (ta.es_puntero or tb.es_puntero):
            if ta.es_puntero and tb.es_puntero:          # p - q
                a, b = self.gen(e.izquierdo), self.gen(e.derecho)
                t = self.temp()
                self.emitir("-", a, b, t, tipo="long")
                tam = tamano_de(ta.base) or 1
                if tam == 1:
                    return t
                t2 = self.temp()
                self.emitir("/", t, constante(tam), t2, tipo="long")
                return t2
            if ta.es_puntero:
                p, i = self.gen(e.izquierdo), self.gen(e.derecho)
                tam = tamano_de(ta.base) or 1
            else:
                i, p = self.gen(e.izquierdo), self.gen(e.derecho)
                tam = tamano_de(tb.base) or 1
            desp = self.escalar(i, tam)
            t = self.temp()
            self.emitir(op, p, desp, t, tipo="ptr")
            return t
        a = self.gen(e.izquierdo)
        b = self.gen(e.derecho)
        if op not in ("<<", ">>") and ta.es_aritmetico and tb.es_aritmetico:
            a = self.convertir(a, ta, tr)
            b = self.convertir(b, tb, tr)
        t = self.temp()
        self.emitir(op, a, b, t, tipo=nombre_corto(tr))
        return t

    def escalar(self, indice: str, tam: int) -> str:
        if tam == 1:
            return indice
        if es_constante(indice):
            return constante(valor_de(indice) * tam)
        t = self.temp()
        self.emitir("*", indice, constante(tam), t, tipo="long")
        return t

    def e_Unaria(self, e: Nodo, usado: bool = True) -> Optional[str]:
        op = e.op
        if op in ("++", "--"):
            return self._incremento(e, prefijo=True, usado=usado)
        if op == "&":
            return self.direccion(self.lvalue(e.operando))
        if op == "*":
            if e.tipo is not None and (e.tipo.es_arreglo or e.tipo.es_funcion):
                return self.gen(e.operando)
            return self.cargar(Deref(self.gen(e.operando)), self._bloque(e.tipo))
        a = self.gen(e.operando)
        if op == "+":
            return self.convertir(a, e.operando.tipo, e.tipo)
        a = self.convertir(a, e.operando.tipo, e.tipo)
        t = self.temp()
        self.emitir("menos" if op == "-" else op, a, res=t, tipo=nombre_corto(e.tipo))
        return t

    def e_Postfija(self, e: Nodo, usado: bool = True) -> Optional[str]:
        return self._incremento(e, prefijo=False, usado=usado)

    def _incremento(self, e: Nodo, prefijo: bool, usado: bool) -> Optional[str]:
        destino = self.lvalue(e.operando)
        t = e.operando.tipo
        paso = constante(tamano_de(t.base) or 1) if t is not None and t.es_puntero else \
            ("1.0" if t is not None and t.es_real else "1")
        op = "+" if e.op == "++" else "-"
        actual = self.cargar(destino)
        anterior = None
        if usado and not prefijo:
            anterior = self.temp()
            self.emitir("=", actual, res=anterior, tipo=nombre_corto(t))
        if isinstance(destino, Var):
            self.emitir(op, destino.nombre, paso, destino.nombre, tipo=nombre_corto(t))
            nuevo = destino.nombre
        else:
            nuevo = self.temp()
            self.emitir(op, actual, paso, nuevo, tipo=nombre_corto(t))
            self.guardar(destino, nuevo)
        if not usado:
            return None
        return anterior if not prefijo else nuevo

    def e_Asignacion(self, e: Nodo, usado: bool = True) -> Optional[str]:
        destino = self.lvalue(e.destino)
        td = e.destino.tipo
        if e.op == "=":
            v = self.gen(e.valor)
            v = self.convertir(v, e.valor.tipo, td)
            return self.guardar_directo(destino, v, self._bloque(td))
        binop = e.op[:-1]
        actual = self.cargar(destino)
        tv = decaer(e.valor.tipo)
        b = self.gen(e.valor)
        if td is not None and td.es_puntero and binop in ("+", "-"):
            b = self.escalar(b, tamano_de(td.base) or 1)
            calculo = td
        elif binop in ("<<", ">>"):
            calculo = td
        else:
            calculo = conversion_aritmetica(td, tv) if (td.es_aritmetico and tv.es_aritmetico) else td
        a = self.convertir(actual, td, calculo)
        b = self.convertir(b, tv, calculo)
        if isinstance(destino, Var) and a == destino.nombre and calculo is td:
            self.emitir(binop, a, b, destino.nombre, tipo=nombre_corto(td))
            return destino.nombre
        t = self.temp()
        self.emitir(binop, a, b, t, tipo=nombre_corto(calculo))
        r = self.convertir(t, calculo, td)
        return self.guardar_directo(destino, r)

    def guardar_directo(self, destino, v: Optional[str], tam: int | None = None) -> Optional[str]:
        """Guarda v; si v es un temporal recién calculado, la operación escribe directo en la variable."""
        if v is None:
            return None
        if tam:
            self.guardar(destino, v, tam)
            return v if not isinstance(destino, Var) else destino.nombre
        if isinstance(destino, Var) and v in self.temporales and self.codigo:
            ultima = self.codigo[-1]
            if ultima.res == v and ultima.op not in ("label", "goto", "if", "ifFalse") \
                    and not self._temporal_usado_antes(v):
                ultima.res = destino.nombre
                self.temporales.discard(v)
                return destino.nombre
        self.guardar(destino, v)
        return v if not isinstance(destino, Var) else destino.nombre

    def _temporal_usado_antes(self, v: str) -> bool:
        definiciones = 0
        for q in self.codigo:
            if q.res == v:
                definiciones += 1
            if v in (q.arg1, q.arg2):
                return True
        return definiciones > 1

    def e_Llamada(self, e: Nodo, usado: bool = True) -> Optional[str]:
        f = e.funcion
        tf = decaer(f.tipo) if f.tipo is not None else None
        ft = tf.base if (tf is not None and tf.es_puntero and tf.base.es_funcion) else None
        valores = []
        for i, a in enumerate(e.argumentos):
            v = self.gen(a)
            if ft is not None and i < len(ft.parametros) and not ft.sin_prototipo:
                v = self.convertir(v, a.tipo, ft.parametros[i])
            elif a.tipo is not None and isinstance(a.tipo, TipoBasico) and a.tipo.nombre == "float":
                v = self.convertir(v, a.tipo, TipoBasico("double"))   # promoción de argumentos
            valores.append(v)
        if f.clase == "Identificador" and f.simbolo is not None and f.simbolo.categoria == "función":
            nombre = f.simbolo.nombre_ir
        else:
            nombre = self.gen(f)
        self.linea = e.linea
        for v in valores:
            self.emitir("param", v)
        retorno = ft.retorno if ft is not None else None
        if not usado or retorno is None or retorno.sin_calificar().es_void:
            self.emitir("call", nombre, constante(len(valores)))
            return None
        t = self.temp()
        self.emitir("call", nombre, constante(len(valores)), t, tipo=nombre_corto(retorno))
        return t

    @staticmethod
    def _bloque(t: Optional[Tipo]) -> int | None:
        """Tamaño en bytes si el valor es una estructura que se copia completa."""
        if t is not None and t.sin_calificar().es_struct:
            return tamano_de(t)
        return None

    def e_Indice(self, e: Nodo) -> str:
        if e.tipo is not None and e.tipo.es_arreglo:
            return self.direccion(self.lvalue(e))
        return self.cargar(self.lvalue(e), self._bloque(e.tipo))

    def e_AccesoMiembro(self, e: Nodo) -> str:
        if e.tipo is not None and e.tipo.es_arreglo:
            return self.direccion(self.lvalue(e))
        return self.cargar(self.lvalue(e), self._bloque(e.tipo))

    def e_Ternaria(self, e: Nodo, usado: bool = True) -> Optional[str]:
        falso, fin = self.nueva_etiqueta(), self.nueva_etiqueta()
        t = self.temp() if usado else None
        self.condicion(e.condicion, None, falso)
        a = self.gen(e.si_verdadero, usado)
        if usado:
            a = self.convertir(a, e.si_verdadero.tipo, e.tipo)
            self.emitir("=", a, res=t, tipo=nombre_corto(e.tipo))
        self.emitir("goto", res=fin)
        self.etiqueta(falso)
        b = self.gen(e.si_falso, usado)
        if usado:
            b = self.convertir(b, e.si_falso.tipo, e.tipo)
            self.emitir("=", b, res=t, tipo=nombre_corto(e.tipo))
        self.etiqueta(fin)
        return t

    def e_Conversion(self, e: Nodo) -> Optional[str]:
        v = self.gen(e.expresion)
        return self.convertir(v, e.expresion.tipo, e.tipo, explicito=True)

    def e_Sizeof(self, e: Nodo) -> str:
        return constante(e.valor_constante or 0)

    def e_Coma(self, e: Nodo, usado: bool = True) -> Optional[str]:
        v = None
        for i, x in enumerate(e.expresiones):
            v = self.gen(x, usado and i == len(e.expresiones) - 1)
        return v

    def e_LiteralCompuesto(self, e: Nodo) -> str:
        t = self.temp()
        self.inicializar(Var(t), e.tipo, e.inicializador)
        return t

    # ================================================================ lvalues
    def lvalue(self, e: Nodo):
        c = e.clase
        if c == "Identificador" and e.simbolo is not None:
            return Var(e.simbolo.nombre_ir)
        if c == "Indice":
            arreglo, indice = e.arreglo, e.indice
            ta = arreglo.tipo
            if ta is not None and decaer(ta).es_entero:       # i[a] equivale a a[i]
                arreglo, indice = indice, arreglo
                ta = arreglo.tipo
            i = self.gen(indice)
            desp = self.escalar(i, tamano_de(e.tipo) or 1)
            if ta is not None and ta.es_arreglo:
                return self.combinar(self.lvalue(arreglo), desp)
            p = self.gen(arreglo)
            return Deref(self.sumar(p, desp))
        if c == "AccesoMiembro":
            desp = constante(e.get("desplazamiento", 0) or 0)
            if e.flecha:
                return Deref(self.sumar(self.gen(e.objeto), desp))
            return self.combinar(self.lvalue(e.objeto), desp)
        if c == "Unaria" and e.op == "*":
            return Deref(self.gen(e.operando))
        return Var(self.gen(e) or "?")

    def sumar(self, a: str, b: str) -> str:
        if es_constante(a) and es_constante(b):
            return constante(valor_de(a) + valor_de(b))
        if b == "0":
            return a
        if a == "0":
            return b
        t = self.temp()
        self.emitir("+", a, b, t, tipo="long")
        return t

    def combinar(self, d, desp: str):
        if isinstance(d, Var):
            return Indexado(d.nombre, desp)
        if isinstance(d, Indexado):
            return Indexado(d.base, self.sumar(d.desplazamiento, desp))
        return Deref(self.sumar(d.puntero, desp))

    def cargar(self, d, tam: int | None = None) -> str:
        """Lee el valor de un lvalue. «tam» indica una copia de bloque (estructura completa)."""
        if isinstance(d, Var):
            return d.nombre
        t = self.temp()
        tipo = f"bloque {tam}" if tam else ""
        if isinstance(d, Indexado):
            self.emitir("[]", d.base, d.desplazamiento, t, tipo=tipo)
        else:
            self.emitir("deref", d.puntero, res=t, tipo=tipo)
        return t

    def guardar(self, d, v: str, tam: int | None = None) -> None:
        tipo = f"bloque {tam}" if tam else ""
        if isinstance(d, Var):
            self.emitir("=", v, res=d.nombre, tipo=tipo)
        elif isinstance(d, Indexado):
            self.emitir("[]=", d.desplazamiento, v, d.base, tipo=tipo)
        else:
            self.emitir("deref=", v, res=d.puntero, tipo=tipo)

    def direccion(self, d) -> str:
        if isinstance(d, Deref):
            return d.puntero
        t = self.temp()
        base = d.nombre if isinstance(d, Var) else d.base
        self.emitir("dir", base, res=t, tipo="ptr")
        if isinstance(d, Indexado) and d.desplazamiento != "0":
            t2 = self.temp()
            self.emitir("+", t, d.desplazamiento, t2, tipo="ptr")
            return t2
        return t


def _info_variable(t: Tipo) -> tuple[int, bool]:
    tam = tamano_de(t)
    agregado = t.es_arreglo or t.es_struct
    if tam is None and t.es_arreglo:
        tam = 1 << 16          # arreglo de longitud variable: se reserva un bloque amplio
    return (tam if tam else 8), agregado


def generar_codigo(programa: Nodo, semantico) -> tuple[list[FuncionIR], dict]:
    g = GeneradorCodigo(programa, semantico)
    return g.generar(), g.globales
