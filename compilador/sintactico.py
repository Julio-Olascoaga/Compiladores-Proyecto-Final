"""
Fase 2 · Análisis sintáctico.

Analizador descendente recursivo (LL) escrito a mano: cada no terminal de la
gramática de C (ver docs/GRAMATICA.md) corresponde a un método de esta clase.
Las expresiones se analizan con un método por nivel de precedencia, de modo
que la estructura del código refleja directamente la gramática.

Puntos delicados de C resueltos aquí:

* Nombres de tipo definidos con typedef: «T * x;» es una declaración si T es
  un tipo y una multiplicación si no lo es. El analizador mantiene una tabla
  de nombres de typedef por ámbito (el clásico «lexer hack»).
* Declaradores: «int *a[3]» y «int (*a)[3]» se construyen con funciones de
  transformación que aplican punteros, arreglos y funciones en el orden que
  dicta la gramática.
* Conversiones «(tipo) expr» frente a expresiones entre paréntesis.

Recuperación de errores:
  - Nivel de frase: si falta «;» y la siguiente sentencia empieza en otra
    línea, se informa el error y se continúa como si estuviera (inserción).
  - Modo pánico: ante cualquier otro error se descartan tokens hasta un punto
    de sincronización («;», «}», «{» o el inicio de una sentencia).
"""
from __future__ import annotations

import difflib
from collections import Counter
from dataclasses import dataclass, field

from .arbol import Nodo
from .diagnosticos import ColectorDiagnosticos
from .tipos import (Tipo, TipoBasico, TipoPuntero, TipoArreglo, TipoFuncion, TipoStruct,
                    TipoEnum, Campo, INT, ERROR, decaer)
from .tokens import (Cat, Token, ESPECIFICADORES_TIPO, CALIFICADORES, ALMACENAMIENTO,
                     OPERADORES_ASIGNACION, PALABRAS_RESERVADAS)

FASE = "sintáctica"
MAX_ERRORES = 60

NIVELES_BINARIOS = (
    ("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="),
    ("<", ">", "<=", ">="), ("<<", ">>"), ("+", "-"), ("*", "/", "%"),
)

INICIO_DE_TIPO = (ESPECIFICADORES_TIPO | CALIFICADORES | ALMACENAMIENTO |
                  {"struct", "union", "enum", "inline", "_Noreturn", "_Alignas", "_Atomic"})
INICIO_DE_SENTENCIA = {"if", "while", "for", "do", "switch", "return", "break", "continue",
                       "goto", "case", "default"} | INICIO_DE_TIPO

COMBINACIONES_VALIDAS = {
    ("void",): "void", ("_Bool",): "_Bool", ("char",): "char", ("float",): "float",
    ("double",): "double", ("double", "long"): "long double",
    ("short",): "short", ("int", "short"): "short",
    ("int",): "int", ("long",): "long", ("int", "long"): "long",
    ("long", "long"): "long long", ("int", "long", "long"): "long long",
    (): "int",
}


class ErrorSintactico(Exception):
    def __init__(self, mensaje: str, token: Token, sugerencia: str = "",
                 linea: int | None = None, columna: int | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.token = token
        self.sugerencia = sugerencia
        self.linea = token.linea if linea is None else linea
        self.columna = token.columna if columna is None else columna


class DemasiadosErrores(Exception):
    pass


@dataclass
class Especificacion:
    tipo: Tipo
    almacenamiento: str | None
    texto: str
    linea: int
    columna: int
    archivo: str
    definiciones: list = field(default_factory=list)
    en_linea: bool = False


def describir(t: Token) -> str:
    if t.cat == Cat.FIN:
        return "el final del archivo"
    if t.cat == Cat.CADENA:
        return f"la cadena {t.lexema if len(t.lexema) < 24 else t.lexema[:22] + '…'}"
    return f"«{t.lexema}»"


class AnalizadorSintactico:
    def __init__(self, tokens: list[Token], diag: ColectorDiagnosticos):
        self.toks = tokens
        self.p = 0
        self.diag = diag
        self.ambitos_nombres: list[dict[str, Tipo | None]] = [{}]   # typedef → Tipo; ordinario → None
        self.ambitos_etiquetas: list[dict[str, Tipo]] = [{}]       # struct/union/enum
        self.errores = 0
        self._ultimo_error_en = -1
        # Supresión de errores en cascada: una vez que una línea tiene un error (léxico o
        # sintáctico), los siguientes errores sintácticos en esa misma línea se omiten.
        self.lineas_con_error = {d.linea for d in diag.lista if d.severidad == "error"}

    # ================================================================ utilidades
    @property
    def t(self) -> Token:
        return self.toks[self.p] if self.p < len(self.toks) else self.toks[-1]

    def ver(self, k: int = 1) -> Token:
        j = self.p + k
        return self.toks[j] if j < len(self.toks) else self.toks[-1]

    @property
    def anterior(self) -> Token:
        return self.toks[self.p - 1] if self.p > 0 else self.toks[0]

    def es(self, *lexemas: str) -> bool:
        return self.t.es(*lexemas)

    def consumir(self) -> Token:
        tok = self.t
        if tok.cat != Cat.FIN:
            self.p += 1
        return tok

    def aceptar(self, lexema: str) -> Token | None:
        return self.consumir() if self.es(lexema) else None

    def esperar(self, lexema: str, contexto: str = "", abierto: Token | None = None) -> Token:
        if self.es(lexema):
            return self.consumir()
        sufijo = f" {contexto}" if contexto else ""
        if abierto is not None and lexema in ")]}":
            msg = (f"Falta «{lexema}» para cerrar el «{abierto.lexema}» de la línea {abierto.linea}"
                   f"{sufijo}; se encontró {describir(self.t)}")
        else:
            msg = f"Se esperaba «{lexema}»{sufijo} y se encontró {describir(self.t)}"
        raise ErrorSintactico(msg, self.t)

    def esperar_pyc(self, contexto: str) -> None:
        """«;» con recuperación a nivel de frase."""
        if self.es(";"):
            self.consumir()
            return
        prev = self.anterior
        sugerencia = self._sugerir_palabra_reservada(prev)
        if self.t.linea > prev.linea or self.t.cat == Cat.FIN or self.es("}"):
            self.reportar(ErrorSintactico(
                f"Falta «;» {contexto}", prev,
                sugerencia or f"Agregue «;» después de «{prev.lexema}».",
                prev.linea, prev.columna + len(prev.lexema)))
            return
        raise ErrorSintactico(f"Se esperaba «;» {contexto} y se encontró {describir(self.t)}",
                              self.t, sugerencia)

    def _sugerir_palabra_reservada(self, tok: Token) -> str:
        if tok.cat != Cat.IDENTIFICADOR:
            return ""
        parecidas = difflib.get_close_matches(tok.lexema, list(PALABRAS_RESERVADAS), n=1, cutoff=0.75)
        return f"¿Quiso escribir la palabra reservada «{parecidas[0]}»?" if parecidas else ""

    def nodo(self, clase: str, tok: Token, **campos) -> Nodo:
        n = Nodo(clase, tok.linea, tok.columna, **campos)
        n.archivo = tok.archivo
        return n

    def reportar(self, e: ErrorSintactico) -> None:
        if self.p == self._ultimo_error_en:
            return
        self._ultimo_error_en = self.p
        self.errores += 1
        if not e.token.archivo and e.linea not in self.lineas_con_error:
            self.lineas_con_error.add(e.linea)
            self.diag.error(FASE, e.mensaje, e.linea, e.columna, e.sugerencia)
        if self.errores >= MAX_ERRORES:
            raise DemasiadosErrores()

    def sincronizar(self) -> None:
        """Modo pánico: descarta tokens hasta un punto seguro."""
        linea = self.t.linea
        while self.t.cat != Cat.FIN:
            if self.es(";"):
                self.consumir()
                return
            if self.es("}", "{"):
                return
            if self.t.linea > linea and self.t.cat == Cat.RESERVADA \
                    and self.t.lexema in INICIO_DE_SENTENCIA:
                return
            self.consumir()

    def sincronizar_global(self) -> None:
        """Recuperación fuera de funciones: salta hasta «;» o un bloque { … } completo."""
        while self.t.cat != Cat.FIN:
            if self.es(";"):
                self.consumir()
                return
            if self.es("{"):
                nivel = 0
                while self.t.cat != Cat.FIN:
                    if self.es("{"):
                        nivel += 1
                    elif self.es("}"):
                        nivel -= 1
                        if nivel == 0:
                            self.consumir()
                            return
                    self.consumir()
                return
            if self.es("}"):
                return
            self.consumir()

    # ================================================================ ámbitos de nombres
    def entrar_ambito(self) -> None:
        self.ambitos_nombres.append({})
        self.ambitos_etiquetas.append({})

    def salir_ambito(self) -> None:
        if len(self.ambitos_nombres) > 1:
            self.ambitos_nombres.pop()
            self.ambitos_etiquetas.pop()

    def declarar_nombre(self, nombre: str, tipo_typedef: Tipo | None) -> None:
        self.ambitos_nombres[-1][nombre] = tipo_typedef

    def tipo_typedef(self, nombre: str) -> Tipo | None:
        for ambito in reversed(self.ambitos_nombres):
            if nombre in ambito:
                return ambito[nombre]
        return None

    def es_typedef(self, nombre: str) -> bool:
        return self.tipo_typedef(nombre) is not None

    def es_inicio_de_tipo(self, k: int = 0) -> bool:
        tok = self.ver(k) if k else self.t
        if tok.cat == Cat.RESERVADA:
            return tok.lexema in INICIO_DE_TIPO
        return tok.cat == Cat.IDENTIFICADOR and self.es_typedef(tok.lexema)

    # ================================================================ programa
    def programa(self) -> Nodo:
        declaraciones: list[Nodo] = []
        try:
            while self.t.cat != Cat.FIN:
                inicio = self.p
                try:
                    declaraciones.extend(self.declaracion_externa())
                except ErrorSintactico as e:
                    self.reportar(e)
                    self.sincronizar_global()
                    if self.p == inicio:
                        self.consumir()
        except DemasiadosErrores:
            self.diag.nota(FASE, f"Se detuvo el análisis sintáctico después de {MAX_ERRORES} errores",
                           self.t.linea, self.t.columna)
        return Nodo("Programa", 1, 1, declaraciones=declaraciones)

    def declaracion_externa(self) -> list[Nodo]:
        t0 = self.t
        if self.es(";"):
            self.consumir()
            if not t0.archivo:
                self.diag.advertencia(FASE, "Punto y coma sobrante fuera de una función",
                                      t0.linea, t0.columna)
            return []
        if self.es("}"):
            self.consumir()
            raise ErrorSintactico("Llave de cierre «}» sin una llave de apertura correspondiente",
                                  t0, "Revise que cada «{» tenga su «}» y viceversa.")

        espec = self.especificadores()
        if espec is None:
            if self.t.cat == Cat.IDENTIFICADOR and self.ver().es("(") and self._parece_definicion():
                self.diag.advertencia(FASE, f"La función «{self.t.lexema}» no declara un tipo de "
                                      f"retorno; se asume int (estilo C89)",
                                      self.t.linea, self.t.columna,
                                      "Escriba el tipo de retorno explícitamente, por ejemplo «int».")
                espec = Especificacion(INT, None, "int", self.t.linea, self.t.columna, self.t.archivo)
            else:
                if self.t.cat == Cat.IDENTIFICADOR or (self.t.cat == Cat.RESERVADA and
                                                       self.t.lexema in INICIO_DE_SENTENCIA):
                    raise ErrorSintactico(
                        f"Se encontró {describir(self.t)} fuera de una función; en ese nivel solo "
                        f"se permiten declaraciones y definiciones de funciones", self.t,
                        "Mueva la sentencia al cuerpo de una función (por ejemplo, dentro de main).")
                raise ErrorSintactico(f"Se esperaba una declaración y se encontró {describir(self.t)}",
                                      self.t)

        if self.es(";"):
            self.consumir()
            return [self.nodo("Declaracion", t0, especificadores=espec.texto,
                              definiciones=espec.definiciones, declaradores=[],
                              almacenamiento=espec.almacenamiento)]

        nombre, tipo = self.declarador(espec.tipo)
        if tipo.es_funcion and self.es("{"):
            return [*self._definiciones_sueltas(espec), self.definicion_funcion(espec, nombre, tipo)]
        if tipo.es_funcion and self.es_inicio_de_tipo() and not self.es("const"):
            raise ErrorSintactico("Las definiciones de función al estilo K&R (tipos de parámetros "
                                  "después de los paréntesis) no están soportadas", self.t,
                                  "Escriba los tipos dentro de la lista de parámetros: "
                                  "int f(int a, int b) { … }")
        return [self.lista_declaradores(espec, nombre, tipo, t0)]

    def _definiciones_sueltas(self, espec: Especificacion) -> list[Nodo]:
        if not espec.definiciones:
            return []
        primero = espec.definiciones[0]
        n = Nodo("Declaracion", primero.linea, primero.columna, especificadores=espec.texto,
                 definiciones=espec.definiciones, declaradores=[], almacenamiento=None)
        n.archivo = espec.archivo
        return [n]

    def _parece_definicion(self) -> bool:
        """IDENT ( … ) {  → definición de función sin tipo de retorno."""
        j = self.p + 1
        nivel = 0
        while j < len(self.toks):
            t = self.toks[j]
            if t.es("("):
                nivel += 1
            elif t.es(")"):
                nivel -= 1
                if nivel == 0:
                    return j + 1 < len(self.toks) and self.toks[j + 1].es("{")
            elif t.cat == Cat.FIN or t.es(";", "{", "}"):
                return False
            j += 1
        return False

    def definicion_funcion(self, espec: Especificacion, nombre: Token | None, tipo: TipoFuncion) -> Nodo:
        if nombre is None:
            raise ErrorSintactico("La definición de función no tiene nombre", self.t)
        self.declarar_nombre(nombre.lexema, None)
        self.entrar_ambito()
        parametros = []
        for (ptok, ptipo, linea, col) in tipo.declaraciones_param:
            if ptok is not None:
                self.declarar_nombre(ptok.lexema, None)
            p = Nodo("Parametro", linea, col, nombre=ptok.lexema if ptok else None,
                     tipo_decl=decaer(ptipo) if (ptipo.es_arreglo or ptipo.es_funcion) else ptipo)
            p.archivo = nombre.archivo
            parametros.append(p)
        cuerpo = self.bloque(nuevo_ambito=False)
        self.salir_ambito()
        return self.nodo("Funcion", nombre, nombre=nombre.lexema, tipo_funcion=tipo,
                         parametros=parametros, cuerpo=cuerpo, almacenamiento=espec.almacenamiento,
                         linea_fin=self.anterior.linea)

    def lista_declaradores(self, espec: Especificacion, nombre: Token | None, tipo: Tipo,
                           t0: Token) -> Nodo:
        declaradores: list[Nodo] = []
        while True:
            if nombre is None:
                raise ErrorSintactico(f"Se esperaba un nombre en la declaración y se encontró "
                                      f"{describir(self.t)}", self.t)
            if espec.almacenamiento == "typedef":
                self.declarar_nombre(nombre.lexema, tipo)
                declaradores.append(self.nodo("Typedef", nombre, nombre=nombre.lexema, tipo_decl=tipo))
                if self.es("="):
                    raise ErrorSintactico("Un typedef no puede tener inicializador", self.t)
            else:
                self.declarar_nombre(nombre.lexema, None)
                inicial = None
                if self.aceptar("="):
                    inicial = self.inicializador()
                declaradores.append(self.nodo("Variable", nombre, nombre=nombre.lexema, tipo_decl=tipo,
                                              inicializador=inicial,
                                              almacenamiento=espec.almacenamiento))
            if not self.aceptar(","):
                break
            nombre, tipo = self.declarador(espec.tipo)
        self.esperar_pyc("al final de la declaración")
        return self.nodo("Declaracion", t0, especificadores=espec.texto,
                         definiciones=espec.definiciones, declaradores=declaradores,
                         almacenamiento=espec.almacenamiento)

    # ================================================================ especificadores
    def especificadores(self, permitir_almacenamiento: bool = True) -> Especificacion | None:
        inicio = self.t
        almacenamiento = None
        const = volatile = en_linea = False
        palabras: list[Token] = []
        nombrado: Tipo | None = None
        definiciones: list[Nodo] = []
        texto: list[str] = []
        consumio = False

        while True:
            t = self.t
            if t.cat == Cat.RESERVADA:
                lx = t.lexema
                if lx in ALMACENAMIENTO:
                    if not permitir_almacenamiento and lx != "register":
                        raise ErrorSintactico(f"No se permite «{lx}» en este lugar", t)
                    if almacenamiento and almacenamiento != lx:
                        self.reportar(ErrorSintactico(
                            f"Más de una clase de almacenamiento: «{almacenamiento}» y «{lx}»", t))
                    almacenamiento = lx
                elif lx in ("const",):
                    const = True
                elif lx in ("volatile",):
                    volatile = True
                elif lx in ("restrict", "_Atomic"):
                    pass
                elif lx in ("inline", "_Noreturn"):
                    en_linea = True
                elif lx in ("struct", "union", "enum"):
                    if nombrado is not None or palabras:
                        raise ErrorSintactico(f"Dos tipos en la misma declaración: «{lx}» después "
                                              f"de otro especificador de tipo", t)
                    if lx == "enum":
                        nombrado, definicion = self.especificador_enum()
                    else:
                        nombrado, definicion = self.especificador_struct()
                    if definicion is not None:
                        definiciones.append(definicion)
                    texto.append(str(nombrado))
                    consumio = True
                    continue
                elif lx in ESPECIFICADORES_TIPO:
                    if nombrado is not None:
                        raise ErrorSintactico(f"Dos tipos en la misma declaración: «{lx}» después "
                                              f"de «{nombrado}»", t)
                    palabras.append(t)
                elif lx == "_Alignas":
                    self.consumir()
                    abre = self.esperar("(")
                    nivel = 1
                    while nivel and self.t.cat != Cat.FIN:
                        nivel += 1 if self.es("(") else -1 if self.es(")") else 0
                        self.consumir()
                    del abre
                    continue
                else:
                    break
                texto.append(lx)
                self.consumir()
                consumio = True
                continue
            if t.cat == Cat.IDENTIFICADOR and not palabras and nombrado is None \
                    and self.es_typedef(t.lexema):
                # «T x;» con T typedef. Si lo que sigue es «=» o «;», T se está usando como variable.
                if self.ver().es("=", ";", ")", ",", "[", ".", "->", "++", "--") and consumio:
                    break
                nombrado = self.tipo_typedef(t.lexema)
                texto.append(t.lexema)
                self.consumir()
                consumio = True
                continue
            break

        if not consumio:
            return None

        if nombrado is not None:
            tipo = nombrado
        else:
            tipo = self._combinar_tipo(palabras, inicio)
        tipo = tipo.calificado(const, volatile)
        return Especificacion(tipo, almacenamiento, " ".join(texto), inicio.linea, inicio.columna,
                              inicio.archivo, definiciones, en_linea)

    def _combinar_tipo(self, palabras: list[Token], inicio: Token) -> Tipo:
        conteo = Counter(p.lexema for p in palabras)
        sin_signo = conteo.pop("unsigned", 0)
        con_signo = conteo.pop("signed", 0)
        conteo.pop("_Complex", None)
        conteo.pop("_Imaginary", None)
        clave = tuple(sorted(conteo.elements()))
        texto = " ".join(p.lexema for p in palabras)
        if not palabras:
            if not inicio.archivo:
                self.diag.advertencia(FASE, "Declaración sin especificador de tipo; se asume int",
                                      inicio.linea, inicio.columna,
                                      "En C99 y posteriores el tipo es obligatorio.")
            return TipoBasico("int")
        nombre = COMBINACIONES_VALIDAS.get(clave)
        error = nombre is None or (sin_signo and con_signo) or sin_signo > 1 or con_signo > 1 \
            or ((sin_signo or con_signo) and nombre in ("void", "_Bool", "float", "double", "long double"))
        if error:
            if not inicio.archivo:
                self.diag.error(FASE, f"Combinación de especificadores de tipo no válida: «{texto}»",
                                inicio.linea, inicio.columna,
                                "Combinaciones válidas: char, short, int, long, long long, float, "
                                "double, long double, opcionalmente con signed/unsigned (enteros).")
            nombre = nombre or "int"
        t = TipoBasico(nombre, sin_signo=bool(sin_signo) and nombre not in ("float", "double"))
        if con_signo and nombre == "char":
            t.con_signo_explicito = True
        return t

    def especificador_struct(self) -> tuple[Tipo, Nodo | None]:
        palabra = self.consumir()
        es_union = palabra.lexema == "union"
        etiqueta = None
        if self.t.cat == Cat.IDENTIFICADOR:
            etiqueta = self.consumir().lexema
        if not self.es("{"):
            if etiqueta is None:
                raise ErrorSintactico(f"Se esperaba un nombre o «{{» después de «{palabra.lexema}»",
                                      self.t)
            existente = self._buscar_etiqueta(etiqueta)
            if isinstance(existente, TipoStruct) and existente.es_union == es_union:
                return existente, None
            nuevo = TipoStruct(etiqueta, es_union)
            self.ambitos_etiquetas[-1][etiqueta] = nuevo
            return nuevo, None

        # Definición con cuerpo
        tipo: TipoStruct
        previo = self.ambitos_etiquetas[-1].get(etiqueta) if etiqueta else None
        if isinstance(previo, TipoStruct) and not previo.completo and previo.es_union == es_union:
            tipo = previo
        else:
            if isinstance(previo, TipoStruct) and previo.completo and not palabra.archivo:
                self.diag.error(FASE, f"Redefinición de «{palabra.lexema} {etiqueta}» (definida en la "
                                f"línea {previo.linea})", palabra.linea, palabra.columna)
            tipo = TipoStruct(etiqueta, es_union)
            if etiqueta:
                self.ambitos_etiquetas[-1][etiqueta] = tipo
        tipo.linea = palabra.linea
        abre = self.consumir()
        campos: list[Campo] = []
        miembros: list[Nodo] = []
        while not self.es("}") and self.t.cat != Cat.FIN:
            inicio = self.p
            try:
                espec = self.especificadores(permitir_almacenamiento=False)
                if espec is None:
                    raise ErrorSintactico(f"Se esperaba la declaración de un miembro y se encontró "
                                          f"{describir(self.t)}", self.t)
                miembros.extend(espec.definiciones)
                if self.es(";"):
                    self.consumir()
                    if espec.tipo.es_struct:
                        campos.append(Campo(None, espec.tipo, espec.linea, espec.columna))
                    continue
                while True:
                    nombre, t = self.declarador(espec.tipo)
                    bits = None
                    if self.aceptar(":"):
                        bits = self.condicional()
                    if nombre is None and bits is None:
                        raise ErrorSintactico("Se esperaba el nombre del miembro", self.t)
                    linea = nombre.linea if nombre else self.t.linea
                    col = nombre.columna if nombre else self.t.columna
                    campos.append(Campo(nombre.lexema if nombre else None, t, linea, col, bits))
                    m = Nodo("Miembro", linea, col, nombre=nombre.lexema if nombre else None,
                             tipo_decl=t, bits=bits)
                    m.archivo = palabra.archivo
                    miembros.append(m)
                    if not self.aceptar(","):
                        break
                self.esperar_pyc("al final de la declaración del miembro")
            except ErrorSintactico as e:
                self.reportar(e)
                self.sincronizar()
                if self.p == inicio:
                    self.consumir()
        if self.t.cat == Cat.FIN:
            raise ErrorSintactico(f"Falta «}}» para cerrar la definición de «{palabra.lexema}» "
                                  f"de la línea {abre.linea}", self.t)
        self.consumir()
        tipo.campos = campos
        definicion = self.nodo("DefinicionStruct", palabra, tipo_decl=tipo, miembros=miembros)
        return tipo, definicion

    def _buscar_etiqueta(self, etiqueta: str) -> Tipo | None:
        for ambito in reversed(self.ambitos_etiquetas):
            if etiqueta in ambito:
                return ambito[etiqueta]
        return None

    def especificador_enum(self) -> tuple[Tipo, Nodo | None]:
        palabra = self.consumir()
        etiqueta = None
        if self.t.cat == Cat.IDENTIFICADOR:
            etiqueta = self.consumir().lexema
        if not self.es("{"):
            if etiqueta is None:
                raise ErrorSintactico("Se esperaba un nombre o «{» después de «enum»", self.t)
            existente = self._buscar_etiqueta(etiqueta)
            if isinstance(existente, TipoEnum):
                return existente, None
            nuevo = TipoEnum(etiqueta)
            self.ambitos_etiquetas[-1][etiqueta] = nuevo
            return nuevo, None
        tipo = TipoEnum(etiqueta)
        if etiqueta:
            self.ambitos_etiquetas[-1][etiqueta] = tipo
        abre = self.consumir()
        nodos: list[Nodo] = []
        while not self.es("}"):
            if self.t.cat != Cat.IDENTIFICADOR:
                raise ErrorSintactico(f"Se esperaba el nombre de una constante de enumeración y se "
                                      f"encontró {describir(self.t)}", self.t)
            nombre = self.consumir()
            valor = self.condicional() if self.aceptar("=") else None
            self.declarar_nombre(nombre.lexema, None)
            tipo.enumeradores.append((nombre.lexema, valor, nombre.linea, nombre.columna))
            nodos.append(self.nodo("Enumerador", nombre, nombre=nombre.lexema, valor=valor))
            if not self.aceptar(","):
                break
        self.esperar("}", "al final de la enumeración", abre)
        tipo.completo = True
        return tipo, self.nodo("DefinicionEnum", palabra, tipo_decl=tipo, enumeradores=nodos)

    # ================================================================ declaradores
    def declarador(self, base: Tipo, abstracto: bool | None = False) -> tuple[Token | None, Tipo]:
        """abstracto: False = debe tener nombre; True = sin nombre; None = cualquiera."""
        nombre, transformar = self._declarador(abstracto)
        if nombre is None and abstracto is False:
            raise ErrorSintactico(f"Se esperaba un identificador y se encontró {describir(self.t)}",
                                  self.t, self._sugerencia_identificador())
        return nombre, transformar(base)

    def _sugerencia_identificador(self) -> str:
        if self.t.cat == Cat.RESERVADA:
            return f"«{self.t.lexema}» es una palabra reservada y no puede usarse como nombre."
        if self.t.cat in (Cat.ENTERO, Cat.REAL):
            return "Los identificadores no pueden empezar con un dígito."
        return ""

    def _declarador(self, abstracto):
        punteros: list[bool] = []
        while self.es("*"):
            self.consumir()
            const = False
            while self.t.cat == Cat.RESERVADA and self.t.lexema in CALIFICADORES:
                const = const or self.t.lexema == "const"
                self.consumir()
            punteros.append(const)
        nombre, directo = self._declarador_directo(abstracto)

        def transformar(base: Tipo) -> Tipo:
            t = base
            for const in punteros:
                t = TipoPuntero(t, const)
            return directo(t)
        return nombre, transformar

    def _es_agrupacion(self) -> bool:
        sig = self.ver()
        if sig.es("*", "(", "["):
            return True
        return sig.cat == Cat.IDENTIFICADOR and not self.es_typedef(sig.lexema)

    def _declarador_directo(self, abstracto):
        nombre: Token | None = None
        interior = None
        if self.t.cat == Cat.IDENTIFICADOR and abstracto is not True:
            nombre = self.consumir()
        elif self.es("(") and self._es_agrupacion():
            abre = self.consumir()
            nombre, interior = self._declarador(abstracto)
            self.esperar(")", "en el declarador", abre)
        sufijos = []
        while True:
            if self.es("["):
                sufijos.append(self._sufijo_arreglo())
            elif self.es("("):
                sufijos.append(self._sufijo_funcion())
            else:
                break

        def transformar(t: Tipo) -> Tipo:
            for s in reversed(sufijos):
                t = s(t)
            return interior(t) if interior else t
        return nombre, transformar

    def _sufijo_arreglo(self):
        abre = self.consumir()
        while self.t.cat == Cat.RESERVADA and self.t.lexema in (CALIFICADORES | {"static"}):
            self.consumir()
        expr = None
        if self.es("*") and self.ver().es("]"):
            self.consumir()
        elif not self.es("]"):
            expr = self.asignacion()
        self.esperar("]", "en la declaración del arreglo", abre)
        tamano = expr.valor if (expr is not None and expr.clase == "Constante"
                                and isinstance(expr.valor, int)) else None
        return lambda t, e=expr, n=tamano: TipoArreglo(t, n, e)

    def _sufijo_funcion(self):
        abre = self.consumir()
        params: list[tuple] = []
        variadica = False
        sin_prototipo = False
        if self.es(")"):
            sin_prototipo = True
        elif self.es("void") and self.ver().es(")"):
            self.consumir()
        else:
            while True:
                if self.es("..."):
                    self.consumir()
                    variadica = True
                    break
                inicio = self.t
                espec = self.especificadores()
                if espec is None:
                    if self.t.cat == Cat.IDENTIFICADOR:
                        tok = self.consumir()
                        if not tok.archivo:
                            self.diag.error(FASE, f"Falta el tipo del parámetro «{tok.lexema}»",
                                            tok.linea, tok.columna,
                                            f"Escriba el tipo antes del nombre, por ejemplo «int {tok.lexema}».")
                        params.append((tok, INT, tok.linea, tok.columna))
                    else:
                        raise ErrorSintactico(f"Se esperaba la declaración de un parámetro y se "
                                              f"encontró {describir(self.t)}", self.t)
                else:
                    nombre, t = self.declarador(espec.tipo, abstracto=None)
                    params.append((nombre, t, nombre.linea if nombre else inicio.linea,
                                   nombre.columna if nombre else inicio.columna))
                if not self.aceptar(","):
                    break
        self.esperar(")", "al final de la lista de parámetros", abre)

        def transformar(retorno: Tipo, params=params, variadica=variadica, sp=sin_prototipo):
            tipos = [decaer(p[1]) if (p[1].es_arreglo or p[1].es_funcion) else p[1] for p in params]
            f = TipoFuncion(retorno, tipos, variadica, sp)
            f.declaraciones_param = params
            return f
        return transformar

    def nombre_de_tipo(self) -> Tipo:
        espec = self.especificadores(permitir_almacenamiento=False)
        if espec is None:
            raise ErrorSintactico(f"Se esperaba un nombre de tipo y se encontró {describir(self.t)}",
                                  self.t)
        _, t = self.declarador(espec.tipo, abstracto=True)
        return t

    # ================================================================ inicializadores
    def inicializador(self) -> Nodo:
        if self.es("{"):
            abre = self.consumir()
            elementos: list[Nodo] = []
            while not self.es("}"):
                if (self.es(".") and self.ver().cat == Cat.IDENTIFICADOR) or self.es("["):
                    elementos.append(self.designado())
                else:
                    elementos.append(self.inicializador())
                if not self.aceptar(","):
                    break
            self.esperar("}", "al final de la lista de inicializadores", abre)
            return self.nodo("ListaInicializadores", abre, elementos=elementos)
        return self.asignacion()

    def designado(self) -> Nodo:
        """Designadores encadenados: .a.b[2] = valor  ≡  .a = { .b = { [2] = valor } }"""
        cadena: list[tuple[Token, str | None, Nodo | None]] = []
        while True:
            if self.es(".") and self.ver().cat == Cat.IDENTIFICADOR:
                punto = self.consumir()
                cadena.append((punto, self.consumir().lexema, None))
            elif self.es("["):
                c = self.consumir()
                indice = self.condicional()
                self.esperar("]", "en el designador", c)
                cadena.append((c, None, indice))
            else:
                break
        self.esperar("=", "en el inicializador designado")
        valor = self.inicializador()
        for tok, campo, indice in reversed(cadena[1:]):
            interno = self.nodo("Designado", tok, campo=campo, indice=indice, valor=valor)
            valor = self.nodo("ListaInicializadores", tok, elementos=[interno])
        tok, campo, indice = cadena[0]
        return self.nodo("Designado", tok, campo=campo, indice=indice, valor=valor)

    # ================================================================ sentencias
    def bloque(self, nuevo_ambito: bool = True) -> Nodo:
        abre = self.esperar("{", "al inicio del bloque")
        if nuevo_ambito:
            self.entrar_ambito()
        sentencias: list[Nodo] = []
        while not self.es("}") and self.t.cat != Cat.FIN:
            inicio = self.p
            try:
                sentencias.append(self.sentencia())
            except ErrorSintactico as e:
                self.reportar(e)
                self.sincronizar()
                if self.p == inicio:
                    self.consumir()
        if self.t.cat == Cat.FIN:
            if not abre.archivo:
                self.reportar(ErrorSintactico(
                    "Falta la llave de cierre «}» del bloque que se abre aquí", abre,
                    f"El archivo terminó (línea {self.anterior.linea}) sin cerrar este bloque."))
        else:
            self.consumir()
        if nuevo_ambito:
            self.salir_ambito()
        return self.nodo("Bloque", abre, sentencias=sentencias, linea_fin=self.anterior.linea)

    def sentencia(self) -> Nodo:
        t = self.t
        if t.cat == Cat.RESERVADA:
            lx = t.lexema
            metodo = {
                "if": self.sentencia_if, "while": self.sentencia_while, "do": self.sentencia_do,
                "for": self.sentencia_for, "switch": self.sentencia_switch,
                "case": self.sentencia_case, "default": self.sentencia_default,
                "break": self.sentencia_break, "continue": self.sentencia_continue,
                "return": self.sentencia_return, "goto": self.sentencia_goto,
            }.get(lx)
            if metodo:
                return metodo()
            if lx == "else":
                self.consumir()
                raise ErrorSintactico("«else» sin un «if» correspondiente", t,
                                      "Revise que el if anterior no termine con «;» ni tenga "
                                      "llaves mal cerradas.")
        if self.es("{"):
            return self.bloque()
        if self.es(";"):
            self.consumir()
            return self.nodo("Vacia", t)
        if t.cat == Cat.IDENTIFICADOR and self.ver().es(":") and not self.es_typedef(t.lexema):
            self.consumir()
            self.consumir()
            if self.es("}"):
                return self.nodo("Etiqueta", t, nombre=t.lexema, sentencia=self.nodo("Vacia", self.t))
            return self.nodo("Etiqueta", t, nombre=t.lexema, sentencia=self.sentencia())
        if self.es_inicio_de_tipo():
            return self.declaracion_local()
        expr = self.expresion()
        self.esperar_pyc("al final de la sentencia")
        return self.nodo("SentenciaExpresion", t, expresion=expr)

    def declaracion_local(self) -> Nodo:
        t0 = self.t
        espec = self.especificadores()
        if self.es(";"):
            self.consumir()
            return self.nodo("Declaracion", t0, especificadores=espec.texto,
                             definiciones=espec.definiciones, declaradores=[],
                             almacenamiento=espec.almacenamiento)
        nombre, tipo = self.declarador(espec.tipo)
        if tipo.es_funcion and self.es("{"):
            raise ErrorSintactico(f"No se permite definir la función «{nombre.lexema if nombre else ''}» "
                                  f"dentro de otra función", self.t,
                                  "En C las funciones no se anidan; muévala fuera del bloque. "
                                  "¿Falta una «}» antes de esta línea?")
        return self.lista_declaradores(espec, nombre, tipo, t0)

    def _condicion_entre_parentesis(self, palabra: Token) -> Nodo:
        abre = self.esperar("(", f"después de «{palabra.lexema}»")
        if self.es(")"):
            raise ErrorSintactico(f"La condición de «{palabra.lexema}» está vacía", self.t)
        cond = self.expresion()
        self.esperar(")", f"en la condición de «{palabra.lexema}»", abre)
        return cond

    def sentencia_if(self) -> Nodo:
        palabra = self.consumir()
        cond = self._condicion_entre_parentesis(palabra)
        if self.es(";") and not palabra.archivo:
            self.diag.advertencia(FASE, "El «if» termina con «;»: el cuerpo es una sentencia vacía",
                                  self.t.linea, self.t.columna,
                                  "Si no fue intencional, quite el punto y coma.")
        entonces = self.sentencia()
        sino = self.sentencia() if self.aceptar("else") else None
        return self.nodo("If", palabra, condicion=cond, entonces=entonces, sino=sino)

    def sentencia_while(self) -> Nodo:
        palabra = self.consumir()
        cond = self._condicion_entre_parentesis(palabra)
        if self.es(";") and not palabra.archivo:
            self.diag.advertencia(FASE, "El «while» termina con «;»: el cuerpo del ciclo es una "
                                  "sentencia vacía", self.t.linea, self.t.columna)
        cuerpo = self.sentencia()
        return self.nodo("While", palabra, condicion=cond, cuerpo=cuerpo)

    def sentencia_do(self) -> Nodo:
        palabra = self.consumir()
        cuerpo = self.sentencia()
        if not self.es("while"):
            raise ErrorSintactico(f"Se esperaba «while» después del cuerpo de «do» y se encontró "
                                  f"{describir(self.t)}", self.t)
        mientras = self.consumir()
        cond = self._condicion_entre_parentesis(mientras)
        self.esperar_pyc("después de «do … while(…)»")
        return self.nodo("DoWhile", palabra, cuerpo=cuerpo, condicion=cond)

    def sentencia_for(self) -> Nodo:
        palabra = self.consumir()
        abre = self.esperar("(", "después de «for»")
        self.entrar_ambito()
        try:
            inicio = None
            if self.es_inicio_de_tipo():
                inicio = self.declaracion_local()       # consume el «;»
            elif not self.es(";"):
                e = self.expresion()
                inicio = self.nodo("SentenciaExpresion", palabra, expresion=e)
                self.esperar(";", "después de la inicialización del for")
            else:
                self.consumir()
            cond = None if self.es(";") else self.expresion()
            self.esperar(";", "después de la condición del for")
            incremento = None if self.es(")") else self.expresion()
            self.esperar(")", "al final de la cabecera del for", abre)
            cuerpo = self.sentencia()
        finally:
            self.salir_ambito()
        return self.nodo("For", palabra, inicio=inicio, condicion=cond, incremento=incremento,
                         cuerpo=cuerpo)

    def sentencia_switch(self) -> Nodo:
        palabra = self.consumir()
        expr = self._condicion_entre_parentesis(palabra)
        cuerpo = self.sentencia()
        return self.nodo("Switch", palabra, expresion=expr, cuerpo=cuerpo)

    def _sentencia_etiquetada(self) -> Nodo:
        if self.es("}"):
            return self.nodo("Vacia", self.t)
        return self.sentencia()

    def sentencia_case(self) -> Nodo:
        palabra = self.consumir()
        valor = self.condicional()
        self.esperar(":", "después del valor de «case»")
        return self.nodo("Case", palabra, valor=valor, sentencia=self._sentencia_etiquetada())

    def sentencia_default(self) -> Nodo:
        palabra = self.consumir()
        self.esperar(":", "después de «default»")
        return self.nodo("Default", palabra, sentencia=self._sentencia_etiquetada())

    def sentencia_break(self) -> Nodo:
        palabra = self.consumir()
        self.esperar_pyc("después de «break»")
        return self.nodo("Break", palabra)

    def sentencia_continue(self) -> Nodo:
        palabra = self.consumir()
        self.esperar_pyc("después de «continue»")
        return self.nodo("Continue", palabra)

    def sentencia_return(self) -> Nodo:
        palabra = self.consumir()
        valor = None
        if not self.es(";") and not (self.es("}") and self.t.linea > palabra.linea):
            valor = self.expresion()
        self.esperar_pyc("después de «return»")
        return self.nodo("Return", palabra, valor=valor)

    def sentencia_goto(self) -> Nodo:
        palabra = self.consumir()
        if self.t.cat != Cat.IDENTIFICADOR:
            raise ErrorSintactico("Se esperaba el nombre de una etiqueta después de «goto»", self.t)
        nombre = self.consumir()
        self.esperar_pyc("después de «goto»")
        return self.nodo("Goto", palabra, etiqueta=nombre.lexema)

    # ================================================================ expresiones
    def expresion(self) -> Nodo:
        e = self.asignacion()
        if self.es(","):
            lista = [e]
            while self.aceptar(","):
                lista.append(self.asignacion())
            n = Nodo("Coma", e.linea, e.columna, expresiones=lista)
            n.archivo = self.anterior.archivo
            return n
        return e

    def asignacion(self) -> Nodo:
        izquierdo = self.condicional()
        if self.t.cat == Cat.OPERADOR and self.t.lexema in OPERADORES_ASIGNACION:
            op = self.consumir()
            derecho = self.asignacion()
            return self.nodo("Asignacion", op, op=op.lexema, destino=izquierdo, valor=derecho)
        return izquierdo

    def condicional(self) -> Nodo:
        cond = self.binaria(0)
        if self.es("?"):
            q = self.consumir()
            si = self.expresion()
            self.esperar(":", "en el operador condicional «? :»")
            no = self.condicional()
            return self.nodo("Ternaria", q, condicion=cond, si_verdadero=si, si_falso=no)
        return cond

    def binaria(self, nivel: int) -> Nodo:
        if nivel == len(NIVELES_BINARIOS):
            return self.conversion()
        izquierdo = self.binaria(nivel + 1)
        operadores = NIVELES_BINARIOS[nivel]
        while self.t.cat == Cat.OPERADOR and self.t.lexema in operadores:
            op = self.consumir()
            derecho = self.binaria(nivel + 1)
            izquierdo = self.nodo("Binaria", op, op=op.lexema, izquierdo=izquierdo, derecho=derecho)
        return izquierdo

    def conversion(self) -> Nodo:
        if self.es("(") and self.es_inicio_de_tipo(1):
            abre = self.consumir()
            tipo = self.nombre_de_tipo()
            self.esperar(")", "en la conversión de tipo", abre)
            if self.es("{"):
                inicial = self.inicializador()
                literal = self.nodo("LiteralCompuesto", abre, tipo_destino=tipo, inicializador=inicial)
                return self.postfija_desde(literal)
            operando = self.conversion()
            return self.nodo("Conversion", abre, tipo_destino=tipo, expresion=operando)
        return self.unaria()

    def unaria(self) -> Nodo:
        t = self.t
        if t.es("++", "--"):
            self.consumir()
            return self.nodo("Unaria", t, op=t.lexema, operando=self.unaria())
        if t.es("&", "*", "+", "-", "~", "!"):
            self.consumir()
            return self.nodo("Unaria", t, op=t.lexema, operando=self.conversion())
        if t.es("sizeof", "_Alignof"):
            self.consumir()
            if self.es("(") and self.es_inicio_de_tipo(1):
                abre = self.consumir()
                tipo = self.nombre_de_tipo()
                self.esperar(")", f"después del tipo en «{t.lexema}»", abre)
                return self.nodo("Sizeof", t, tipo_operando=tipo, expresion=None, alineacion=t.lexema != "sizeof")
            return self.nodo("Sizeof", t, tipo_operando=None, expresion=self.unaria(),
                             alineacion=t.lexema != "sizeof")
        return self.postfija()

    def postfija(self) -> Nodo:
        return self.postfija_desde(self.primaria())

    def postfija_desde(self, e: Nodo) -> Nodo:
        while True:
            t = self.t
            if t.es("["):
                self.consumir()
                indice = self.expresion()
                self.esperar("]", "en el subíndice", t)
                e = self.nodo("Indice", t, arreglo=e, indice=indice)
            elif t.es("("):
                self.consumir()
                argumentos: list[Nodo] = []
                if not self.es(")"):
                    while True:
                        argumentos.append(self.asignacion())
                        if not self.aceptar(","):
                            break
                self.esperar(")", "al final de los argumentos de la llamada", t)
                e = self.nodo("Llamada", t, funcion=e, argumentos=argumentos)
            elif t.es(".", "->"):
                self.consumir()
                if self.t.cat != Cat.IDENTIFICADOR:
                    raise ErrorSintactico(f"Se esperaba el nombre de un miembro después de "
                                          f"«{t.lexema}»", self.t)
                miembro = self.consumir()
                e = self.nodo("AccesoMiembro", miembro, objeto=e, miembro=miembro.lexema,
                              flecha=t.lexema == "->")
            elif t.es("++", "--"):
                self.consumir()
                e = self.nodo("Postfija", t, op=t.lexema, operando=e)
            else:
                return e

    def primaria(self) -> Nodo:
        t = self.t
        if t.cat == Cat.IDENTIFICADOR:
            self.consumir()
            return self.nodo("Identificador", t, nombre=t.lexema)
        if t.cat in (Cat.ENTERO, Cat.REAL, Cat.CARACTER):
            self.consumir()
            return self.nodo("Constante", t, texto=t.lexema, valor=t.valor, categoria=t.cat,
                             sufijo=t.sufijo)
        if t.cat == Cat.CADENA:
            partes = [self.consumir()]
            while self.t.cat == Cat.CADENA:     # concatenación de cadenas adyacentes
                partes.append(self.consumir())
            texto = " ".join(p.lexema for p in partes)
            valor = "".join(p.valor or "" for p in partes)
            return self.nodo("Cadena", t, texto=texto, valor=valor)
        if t.es("("):
            self.consumir()
            if self.es(")"):
                raise ErrorSintactico("Paréntesis vacíos: se esperaba una expresión", self.t)
            e = self.expresion()
            self.esperar(")", "", t)
            return e
        if t.cat == Cat.FIN:
            raise ErrorSintactico("El archivo terminó cuando se esperaba una expresión", t)
        if t.cat == Cat.RESERVADA:
            raise ErrorSintactico(f"Se esperaba una expresión y se encontró la palabra reservada "
                                  f"«{t.lexema}»", t)
        raise ErrorSintactico(f"Se esperaba una expresión y se encontró {describir(t)}", t)


def analizar_sintaxis(tokens: list[Token], diag: ColectorDiagnosticos) -> Nodo:
    return AnalizadorSintactico(tokens, diag).programa()
