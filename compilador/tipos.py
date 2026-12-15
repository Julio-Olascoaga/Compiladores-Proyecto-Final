"""
Sistema de tipos de C.

Representa los tipos como un árbol de objetos: un «puntero a arreglo de 10
enteros» es TipoPuntero(TipoArreglo(TipoBasico('int'), 10)). El analizador
sintáctico construye estos objetos al leer los declaradores y el analizador
semántico los usa para verificar expresiones, calcular tamaños en bytes y
aplicar las conversiones aritméticas usuales.

Modelo de datos: LP64 (Linux/macOS de 64 bits): int de 4 bytes, long y
punteros de 8.
"""
from __future__ import annotations

from typing import Optional


class Tipo:
    const = False
    volatile = False

    # ---- clasificación -----------------------------------------------------
    @property
    def es_void(self) -> bool:
        return False

    @property
    def es_entero(self) -> bool:
        return False

    @property
    def es_real(self) -> bool:
        return False

    @property
    def es_aritmetico(self) -> bool:
        return self.es_entero or self.es_real

    @property
    def es_puntero(self) -> bool:
        return False

    @property
    def es_arreglo(self) -> bool:
        return False

    @property
    def es_funcion(self) -> bool:
        return False

    @property
    def es_struct(self) -> bool:
        return False

    @property
    def es_escalar(self) -> bool:
        return self.es_aritmetico or self.es_puntero

    @property
    def es_error(self) -> bool:
        return False

    def calificado(self, const=False, volatile=False) -> "Tipo":
        if not const and not volatile:
            return self
        copia = self._copiar()
        copia.const = self.const or const
        copia.volatile = self.volatile or volatile
        return copia

    def sin_calificar(self) -> "Tipo":
        if not self.const and not self.volatile:
            return self
        copia = self._copiar()
        copia.const = False
        copia.volatile = False
        return copia

    def _copiar(self) -> "Tipo":
        nuevo = object.__new__(type(self))
        nuevo.__dict__.update(self.__dict__)
        return nuevo

    def _prefijo(self) -> str:
        return ("const " if self.const else "") + ("volatile " if self.volatile else "")

    # ---- representación como en C -----------------------------------------
    def __str__(self) -> str:
        return self.declarar("").strip()

    def declarar(self, interior: str) -> str:
        raise NotImplementedError


class TipoError(Tipo):
    """Tipo «comodín» que se asigna a expresiones erróneas para no repetir errores."""

    @property
    def es_error(self):
        return True

    @property
    def es_escalar(self):
        return True

    @property
    def es_aritmetico(self):
        return True

    @property
    def es_entero(self):
        return True

    def declarar(self, interior):
        return "<error>" + (" " + interior if interior else "")


RANGO_ENTERO = {"_Bool": 0, "char": 1, "short": 2, "int": 3, "long": 4, "long long": 5}
TAMANOS = {"void": 1, "_Bool": 1, "char": 1, "short": 2, "int": 4, "long": 8, "long long": 8,
           "float": 4, "double": 8, "long double": 16}


class TipoBasico(Tipo):
    def __init__(self, nombre: str, sin_signo: bool = False, const: bool = False):
        self.nombre = nombre            # void, _Bool, char, short, int, long, long long, float...
        self.sin_signo = sin_signo
        self.con_signo_explicito = False
        self.const = const

    @property
    def es_void(self):
        return self.nombre == "void"

    @property
    def es_entero(self):
        return self.nombre in RANGO_ENTERO

    @property
    def es_real(self):
        return self.nombre in ("float", "double", "long double")

    @property
    def rango(self) -> int:
        return RANGO_ENTERO.get(self.nombre, 10)

    def declarar(self, interior):
        nombre = self.nombre
        if self.sin_signo:
            nombre = "unsigned " + nombre
        elif self.con_signo_explicito and self.nombre == "char":
            nombre = "signed char"
        return self._prefijo() + nombre + (" " + interior if interior else "")


class TipoEnum(Tipo):
    def __init__(self, etiqueta: Optional[str]):
        self.etiqueta = etiqueta
        self.enumeradores: list = []    # (nombre, nodo_valor, linea, columna)
        self.completo = False

    @property
    def es_entero(self):
        return True

    @property
    def rango(self):
        return 3

    sin_signo = False
    nombre = "int"

    def declarar(self, interior):
        base = f"enum {self.etiqueta}" if self.etiqueta else "enum <anónima>"
        return self._prefijo() + base + (" " + interior if interior else "")


class TipoPuntero(Tipo):
    def __init__(self, base: Tipo, const: bool = False):
        self.base = base
        self.const = const

    @property
    def es_puntero(self):
        return True

    def declarar(self, interior):
        calif = (" const" if self.const else "")
        if self.base.es_arreglo or self.base.es_funcion:
            return self.base.declarar(f"(*{calif}{interior})")
        return self.base.declarar(f"*{calif}{interior}")


class TipoArreglo(Tipo):
    def __init__(self, base: Tipo, tamano: Optional[int] = None, expr_tamano=None):
        self.base = base
        self.tamano = tamano            # número de elementos (None = desconocido)
        self.expr_tamano = expr_tamano  # nodo del AST con la expresión de tamaño

    @property
    def es_arreglo(self):
        return True

    def declarar(self, interior):
        n = "" if self.tamano is None else str(self.tamano)
        return self.base.declarar(f"{interior}[{n}]")


class TipoFuncion(Tipo):
    def __init__(self, retorno: Tipo, parametros: list[Tipo], variadica: bool = False,
                 sin_prototipo: bool = False):
        self.retorno = retorno
        self.parametros = parametros
        self.variadica = variadica
        self.sin_prototipo = sin_prototipo   # «int f()»: parámetros no especificados
        self.declaraciones_param: list = []  # [(nombre, tipo, linea, columna)]

    @property
    def es_funcion(self):
        return True

    def declarar(self, interior):
        params = [p.declarar("").strip() for p in self.parametros]
        if self.variadica:
            params.append("...")
        if not params and not self.sin_prototipo:
            params = ["void"]
        return self.retorno.declarar(f"{interior}({', '.join(params)})")


class Campo:
    def __init__(self, nombre: str, tipo: Tipo, linea: int, columna: int, bits=None):
        self.nombre = nombre
        self.tipo = tipo
        self.linea = linea
        self.columna = columna
        self.bits = bits
        self.desplazamiento = 0


class TipoStruct(Tipo):
    def __init__(self, etiqueta: Optional[str], es_union: bool = False):
        self.etiqueta = etiqueta
        self.es_union = es_union
        self.campos: list[Campo] | None = None   # None = tipo incompleto
        self.linea = 0
        self.disposicion_calculada = False
        self.tamano_bytes = 0
        self.alineacion = 1

    @property
    def es_struct(self):
        return True

    @property
    def completo(self) -> bool:
        return self.campos is not None

    @property
    def palabra(self) -> str:
        return "union" if self.es_union else "struct"

    def campo(self, nombre: str) -> Optional[Campo]:
        for c in self.campos or []:
            if c.nombre == nombre:
                return c
            if c.nombre is None and c.tipo.es_struct:      # miembro anónimo
                interno = c.tipo.campo(nombre)
                if interno:
                    return interno
        return None

    def declarar(self, interior):
        base = f"{self.palabra} {self.etiqueta}" if self.etiqueta else f"{self.palabra} <anónima>"
        return self._prefijo() + base + (" " + interior if interior else "")


# --------------------------------------------------------------------------
# Tipos predefinidos más usados
# --------------------------------------------------------------------------
VOID = TipoBasico("void")
BOOL = TipoBasico("_Bool")
CHAR = TipoBasico("char")
INT = TipoBasico("int")
UINT = TipoBasico("int", sin_signo=True)
LONG = TipoBasico("long")
ULONG = TipoBasico("long", sin_signo=True)
FLOAT = TipoBasico("float")
DOUBLE = TipoBasico("double")
ERROR = TipoError()
SIZE_T = ULONG


def tamano_de(t: Tipo) -> Optional[int]:
    """Tamaño en bytes (operador sizeof). None si el tipo es incompleto."""
    t = t.sin_calificar() if not isinstance(t, TipoError) else t
    if isinstance(t, TipoBasico):
        return TAMANOS[t.nombre]
    if isinstance(t, TipoEnum):
        return 4
    if isinstance(t, TipoPuntero):
        return 8
    if isinstance(t, TipoArreglo):
        elem = tamano_de(t.base)
        if t.tamano is None or elem is None:
            return None
        return t.tamano * elem
    if isinstance(t, TipoStruct):
        if not t.completo:
            return None
        calcular_disposicion(t)
        return t.tamano_bytes
    if isinstance(t, TipoFuncion):
        return None
    return 4


def alineacion_de(t: Tipo) -> int:
    if isinstance(t, TipoArreglo):
        return alineacion_de(t.base)
    if isinstance(t, TipoStruct):
        calcular_disposicion(t)
        return t.alineacion
    return min(tamano_de(t) or 1, 8) or 1


def calcular_disposicion(s: TipoStruct) -> None:
    """Asigna el desplazamiento de cada campo respetando la alineación."""
    if s.disposicion_calculada or not s.completo:
        return
    s.disposicion_calculada = True
    desplazamiento = 0
    alineacion = 1
    maximo = 0
    for c in s.campos:
        tam = tamano_de(c.tipo) or 0
        al = alineacion_de(c.tipo)
        alineacion = max(alineacion, al)
        if s.es_union:
            c.desplazamiento = 0
            maximo = max(maximo, tam)
        else:
            if desplazamiento % al:
                desplazamiento += al - desplazamiento % al
            c.desplazamiento = desplazamiento
            desplazamiento += tam
    total = maximo if s.es_union else desplazamiento
    if total % alineacion:
        total += alineacion - total % alineacion
    s.tamano_bytes = total
    s.alineacion = alineacion


# --------------------------------------------------------------------------
# Conversiones
# --------------------------------------------------------------------------
def promover(t: Tipo) -> Tipo:
    """Promoción de enteros: char, short y _Bool se convierten en int."""
    if isinstance(t, TipoEnum):
        return INT
    if isinstance(t, TipoBasico) and t.es_entero and t.rango < 3:
        return INT
    return t.sin_calificar() if isinstance(t, TipoBasico) else t


def conversion_aritmetica(a: Tipo, b: Tipo) -> Tipo:
    """Conversiones aritméticas usuales (C11 §6.3.1.8)."""
    if a.es_error or b.es_error:
        return ERROR
    for nombre in ("long double", "double", "float"):
        if (isinstance(a, TipoBasico) and a.nombre == nombre) or \
                (isinstance(b, TipoBasico) and b.nombre == nombre):
            return TipoBasico(nombre)
    a, b = promover(a), promover(b)
    if not isinstance(a, TipoBasico) or not isinstance(b, TipoBasico):
        return INT
    if a.rango == b.rango:
        return a if a.sin_signo else b
    mayor, menor = (a, b) if a.rango > b.rango else (b, a)
    if mayor.sin_signo or not menor.sin_signo:
        return mayor
    return TipoBasico(mayor.nombre, sin_signo=True)


def decaer(t: Tipo) -> Tipo:
    """Un arreglo se convierte en puntero a su primer elemento; una función, en puntero a función."""
    if isinstance(t, TipoArreglo):
        return TipoPuntero(t.base)
    if isinstance(t, TipoFuncion):
        return TipoPuntero(t)
    return t


def compatibles(a: Tipo, b: Tipo) -> bool:
    """Compatibilidad de tipos (versión simplificada de C11 §6.2.7)."""
    if a.es_error or b.es_error:
        return True
    a, b = a.sin_calificar(), b.sin_calificar()
    if a is b:
        return True
    if isinstance(a, TipoEnum) and isinstance(b, TipoBasico):
        return b.nombre == "int" and not b.sin_signo
    if isinstance(b, TipoEnum) and isinstance(a, TipoBasico):
        return a.nombre == "int" and not a.sin_signo
    if type(a) is not type(b):
        return False
    if isinstance(a, TipoBasico):
        return a.nombre == b.nombre and a.sin_signo == b.sin_signo
    if isinstance(a, TipoPuntero):
        return compatibles(a.base, b.base) and a.base.const == b.base.const
    if isinstance(a, TipoArreglo):
        return compatibles(a.base, b.base) and (a.tamano is None or b.tamano is None or a.tamano == b.tamano)
    if isinstance(a, TipoFuncion):
        if not compatibles(a.retorno, b.retorno):
            return False
        if a.sin_prototipo or b.sin_prototipo:
            return True
        if len(a.parametros) != len(b.parametros) or a.variadica != b.variadica:
            return False
        return all(compatibles(decaer(x), decaer(y)) for x, y in zip(a.parametros, b.parametros))
    if isinstance(a, TipoStruct):
        return a is b or (a.etiqueta is not None and a.etiqueta == b.etiqueta and a.es_union == b.es_union)
    if isinstance(a, TipoEnum):
        return a is b or a.etiqueta == b.etiqueta
    return False


def es_puntero_void(t: Tipo) -> bool:
    return isinstance(t, TipoPuntero) and t.base.sin_calificar().es_void


def nombre_corto(t: Tipo) -> str:
    """Nombre para la tabla de cuádruplas (int, double, ptr...)."""
    if t is None or t.es_error:
        return ""
    if t.es_real:
        return t.nombre if isinstance(t, TipoBasico) else "double"
    if t.es_puntero or t.es_arreglo:
        return "ptr"
    if t.es_struct:
        return str(t)
    if isinstance(t, TipoBasico):
        return str(t.sin_calificar())
    return "int"
