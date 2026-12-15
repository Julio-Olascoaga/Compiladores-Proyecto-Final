"""
Máquina virtual de código de tres direcciones.

Ejecuta las cuádruplas generadas por la fase 4 (y las optimizadas por la
fase 5). Sirve para dos propósitos:

1. Validación: si el código intermedio y el optimizado producen la misma
   salida que el programa compilado con un compilador real, la traducción y
   las optimizaciones conservan el significado del programa.
2. Medición: cuenta las instrucciones ejecutadas antes y después de
   optimizar (mejora dinámica, no solo estática).

Modelo de memoria: cada variable tiene una dirección en una memoria
direccionable por bytes (un diccionario dirección → valor). Los arreglos y
estructuras ocupan un bloque contiguo; x[d] accede a la dirección de x más d
bytes. Los temporales viven en el registro de activación de la función.

Biblioteca: implementa las funciones de E/S, cadenas, memoria y matemáticas
más usadas (printf, scanf, strlen, malloc…). Si el programa usa otra, la
ejecución se detiene con un mensaje claro.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .intermedio import FuncionIR, Cuadrupla, es_constante, valor_de

REALES = {"double", "float", "long double"}
ANCHOS = {"char": 8, "_Bool": 8, "short": 16, "int": 32, "long": 64, "long long": 64, "ptr": 64}
RE_FORMATO = re.compile(r"%([-+ #0]*)(\*|\d+)?(?:\.(\*|\d+))?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGaAcspn%])")
RE_LECTURA = re.compile(r"%(\*)?(\d+)?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGaAcs%]|\[[^\]]*\])")


class FinEjecucion(Exception):
    def __init__(self, codigo: int):
        self.codigo = codigo


class ErrorEjecucion(Exception):
    pass


def ajustar(v, tipo: str):
    if isinstance(v, float) or tipo in REALES:
        return float(v)
    if not isinstance(v, int):
        return v
    sin_signo = tipo.startswith("unsigned ")
    base = tipo.replace("unsigned ", "")
    bits = ANCHOS.get(base, 64 if tipo in ("", "ptr") else 32)
    v &= (1 << bits) - 1
    if not sin_signo and v >= 1 << (bits - 1):
        v -= 1 << bits
    return v


def division_entera(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


@dataclass
class Marco:
    funcion: FuncionIR
    pc: int = 0
    temporales: dict = field(default_factory=dict)
    direcciones: dict = field(default_factory=dict)
    destino: str | None = None


class MaquinaVirtual:
    def __init__(self, funciones: list[FuncionIR], globales: dict[str, tuple[int, bool]],
                 entrada: str = "", limite: int = 3_000_000):
        self.funciones = {f.nombre: f for f in funciones}
        self.memoria: dict[int, object] = {}
        self.siguiente = 4096
        self.salida: list[str] = []
        self.tam_salida = 0
        self.entrada = entrada.encode("utf-8").decode("latin-1")
        self.pos_entrada = 0
        self.limite = limite
        self.pasos = 0
        self.cadenas: dict[str, int] = {}
        self.globales: dict[str, int] = {}
        self.info_global = globales
        self.etiquetas: dict[str, dict[str, int]] = {}
        self.semilla = 1
        for f in funciones:
            self.etiquetas[f.nombre] = {q.res: i for i, q in enumerate(f.instrucciones) if q.op == "label"}
        for nombre, (tam, _) in globales.items():
            self.globales[nombre] = self.reservar(tam)
        self.globales.setdefault("stdin", self.reservar(8))
        self.globales.setdefault("stdout", self.reservar(8))
        self.globales.setdefault("stderr", self.reservar(8))
        self.memoria[self.globales["stdout"]] = 1
        self.memoria[self.globales["stderr"]] = 2

    # ------------------------------------------------------------ memoria
    def reservar(self, tam: int) -> int:
        tam = max(int(tam), 1)
        d = self.siguiente
        self.siguiente += tam + (-tam % 8)
        return d

    def cadena_en_memoria(self, literal: str) -> int:
        if literal not in self.cadenas:
            texto = bytes(literal[1:-1], "utf-8").decode("unicode_escape").encode("latin-1", "replace")
            d = self.reservar(len(texto) + 1)
            for i, b in enumerate(texto):
                self.memoria[d + i] = b if b < 128 else b - 256
            self.memoria[d + len(texto)] = 0
            self.cadenas[literal] = d
        return self.cadenas[literal]

    def leer_cadena(self, d: int, limite: int = 1 << 16) -> str:
        caracteres = []
        while len(caracteres) < limite:
            c = self.memoria.get(d, 0)
            if not isinstance(c, int) or c == 0:
                break
            caracteres.append(chr(c & 0xFF))
            d += 1
        return "".join(caracteres)

    def escribir_cadena(self, d: int, texto: str) -> None:
        for i, ch in enumerate(texto):
            self.memoria[d + i] = ord(ch) if ord(ch) < 128 else ord(ch) - 256
        self.memoria[d + len(texto)] = 0

    def escribir(self, texto: str) -> None:
        if self.tam_salida < 200_000:
            self.salida.append(texto)
            self.tam_salida += len(texto)

    # ------------------------------------------------------------ operandos
    def direccion(self, m: Marco, nombre: str) -> int | None:
        if nombre in m.direcciones:
            return m.direcciones[nombre]
        return self.globales.get(nombre)

    def bloque(self, d: int, tam: int) -> tuple:
        """Copia de un bloque de memoria (valor de una estructura completa)."""
        return ("bloque", tam, {i: self.memoria[d + i] for i in range(tam) if d + i in self.memoria})

    def copiar_bloque(self, d: int, valor, tam: int | None = None) -> None:
        if isinstance(valor, tuple) and valor[0] == "bloque":
            _, n, datos = valor
            for i in range(tam or n):
                self.memoria.pop(d + i, None)
            for i, v in datos.items():
                if tam is None or i < tam:
                    self.memoria[d + i] = v
        elif isinstance(valor, int) and tam:
            # Cadena (o arreglo) en memoria: se copian sus bytes hasta el terminador.
            for i in range(tam):
                c = self.memoria.get(valor + i, 0)
                self.memoria[d + i] = c
                if c == 0:
                    for k in range(i + 1, tam):
                        self.memoria[d + k] = 0
                    break
        else:
            self.memoria[d] = valor

    def leer(self, m: Marco, x: str | None):
        if x is None:
            return 0
        if es_constante(x):
            return valor_de(x) if x not in ("inf", "-inf", "nan") else float(x)
        if x.startswith('"'):
            return self.cadena_en_memoria(x)
        if x in m.temporales:
            return m.temporales[x]
        d = self.direccion(m, x)
        if d is not None:
            info = m.funcion.variables.get(x) or self.info_global.get(x)
            if info and info[1]:
                return self.bloque(d, info[0])
            return self.memoria.get(d, 0)
        if x in self.funciones or x in BIBLIOTECA:
            return ("funcion", x)
        raise ErrorEjecucion(f"Variable desconocida «{x}» durante la ejecución")

    def asignar(self, m: Marco, x: str, v, fuente: str | None = None) -> None:
        d = self.direccion(m, x)
        if d is None:
            m.temporales[x] = v
            return
        info = m.funcion.variables.get(x) or self.info_global.get(x)
        if info and info[1]:
            self.copiar_bloque(d, v, info[0])
            return
        self.memoria[d] = v

    # ------------------------------------------------------------ ejecución
    def ejecutar(self, principal: str = "main") -> dict:
        codigo = 0
        error = None
        try:
            if "(globales)" in self.funciones:
                self._ejecutar_funcion("(globales)", [])
            if principal not in self.funciones:
                raise ErrorEjecucion("El programa no tiene función main")
            codigo = self._ejecutar_funcion(principal, [])
            codigo = codigo if isinstance(codigo, int) else 0
        except FinEjecucion as fin:
            codigo = fin.codigo
        except ErrorEjecucion as e:
            error = str(e)
        except RecursionError:
            error = "Recursión demasiado profunda"
        except (ZeroDivisionError,):
            error = "División entre cero durante la ejecución"
        except (TypeError, ValueError, OverflowError) as e:
            error = f"Operación no válida durante la ejecución ({e})"
        salida = "".join(self.salida).encode("latin-1", "replace").decode("utf-8", "replace")
        return {"salida": salida, "codigo": codigo, "pasos": self.pasos, "error": error,
                "truncada": self.tam_salida >= 200_000}

    def _ejecutar_funcion(self, nombre: str, argumentos: list):
        pila: list[Marco] = []
        marco = self._nuevo_marco(nombre, argumentos)
        parametros: list = []
        while True:
            f = marco.funcion
            if marco.pc >= len(f.instrucciones):
                valor = 0
                if not pila:
                    return valor
                anterior = pila.pop()
                if marco.destino:
                    self.asignar(anterior, marco.destino, valor)
                marco = anterior
                continue
            q = f.instrucciones[marco.pc]
            marco.pc += 1
            o = q.op
            if o in ("label", "func"):
                continue
            self.pasos += 1
            if self.pasos > self.limite:
                raise ErrorEjecucion(f"Se superó el límite de {self.limite:,} instrucciones "
                                     f"(¿ciclo infinito?)")
            if o == "endfunc" or o == "return":
                valor = self.leer(marco, q.arg1) if (o == "return" and q.arg1 is not None) else 0
                if not pila:
                    return valor
                destino = marco.destino
                marco = pila.pop()
                if destino:
                    self.asignar(marco, destino, valor)
                continue
            if o == "=":
                v = self.leer(marco, q.arg1)
                if q.arg1 and q.arg1.startswith('"') and self._tam_bloque(q) is None:
                    v = self.cadena_en_memoria(q.arg1)
                self.asignar(marco, q.res, v, q.arg1)
            elif o in BINARIOS:
                self.asignar(marco, q.res, self.binaria(o, self.leer(marco, q.arg1),
                                                        self.leer(marco, q.arg2), q.tipo))
            elif o == "menos":
                self.asignar(marco, q.res, ajustar(-self.leer(marco, q.arg1), q.tipo or "int"))
            elif o == "!":
                self.asignar(marco, q.res, int(not self.leer(marco, q.arg1)))
            elif o == "~":
                self.asignar(marco, q.res, ajustar(~int(self.leer(marco, q.arg1)), q.tipo or "int"))
            elif o == "cast":
                v = self.leer(marco, q.arg1)
                destino = q.arg2 or "int"
                if destino == "signed char":
                    destino = "char"
                if destino == "_Bool":
                    v = int(bool(v))
                elif destino in REALES:
                    v = float(v)
                elif isinstance(v, float):
                    v = ajustar(int(v), destino)
                else:
                    v = ajustar(v, destino)
                self.asignar(marco, q.res, v)
            elif o == "dir":
                d = self.direccion(marco, q.arg1)
                self.asignar(marco, q.res, d if d is not None else ("funcion", q.arg1))
            elif o == "deref":
                p = self.leer(marco, q.arg1)
                self._validar_puntero(p)
                tam = self._tam_bloque(q)
                self.asignar(marco, q.res, self.bloque(p, tam) if tam else self.memoria.get(p, 0))
            elif o == "deref=":
                p = self.leer(marco, q.res)
                self._validar_puntero(p)
                self.copiar_bloque(p, self.leer(marco, q.arg1), self._tam_bloque(q))
            elif o == "[]":
                base = self.direccion(marco, q.arg1)
                if base is None:
                    base = self.leer(marco, q.arg1)
                d = base + int(self.leer(marco, q.arg2))
                tam = self._tam_bloque(q)
                self.asignar(marco, q.res, self.bloque(d, tam) if tam else self.memoria.get(d, 0))
            elif o == "[]=":
                base = self.direccion(marco, q.res)
                if base is None:
                    base = self.leer(marco, q.res)
                self.copiar_bloque(base + int(self.leer(marco, q.arg1)), self.leer(marco, q.arg2),
                                   self._tam_bloque(q))
            elif o == "goto":
                marco.pc = self.etiquetas[f.nombre][q.res]
            elif o in ("if", "ifFalse"):
                if q.rel:
                    c = self.binaria(q.rel, self.leer(marco, q.arg1), self.leer(marco, q.arg2), "")
                else:
                    c = self.leer(marco, q.arg1)
                c = bool(c) if not isinstance(c, tuple) else True
                if c == (o == "if"):
                    marco.pc = self.etiquetas[f.nombre][q.res]
            elif o == "param":
                parametros.append(self.leer(marco, q.arg1))
            elif o == "call":
                n = int(q.arg2 or 0)
                args = parametros[len(parametros) - n:] if n else []
                del parametros[len(parametros) - n:]
                objetivo = q.arg1
                if objetivo not in self.funciones and objetivo not in BIBLIOTECA:
                    v = self.leer(marco, objetivo)
                    if isinstance(v, tuple) and v[0] == "funcion":
                        objetivo = v[1]
                if objetivo in self.funciones:
                    if len(pila) > 20000:
                        raise ErrorEjecucion("Recursión demasiado profunda (desbordamiento de pila)")
                    nuevo = self._nuevo_marco(objetivo, args)
                    nuevo.destino = q.res
                    pila.append(marco)
                    marco = nuevo
                    continue
                if objetivo in BIBLIOTECA:
                    v = BIBLIOTECA[objetivo](self, args)
                    if q.res:
                        self.asignar(marco, q.res, v if v is not None else 0)
                else:
                    raise ErrorEjecucion(f"La máquina virtual no implementa la función «{objetivo}»")
            else:
                raise ErrorEjecucion(f"Instrucción desconocida «{o}»")

    @staticmethod
    def _tam_bloque(q: Cuadrupla) -> int | None:
        if q.tipo.startswith("bloque "):
            return int(q.tipo.split()[1])
        return None

    def _validar_puntero(self, p) -> None:
        if not isinstance(p, int) or p == 0:
            raise ErrorEjecucion("Acceso a memoria mediante un puntero nulo o no válido")

    def _nuevo_marco(self, nombre: str, argumentos: list) -> Marco:
        f = self.funciones[nombre]
        m = Marco(f)
        for var, (tam, _) in f.variables.items():
            m.direcciones[var] = self.reservar(tam)
        for nombre_p, valor in zip(f.parametros, argumentos):
            tam = f.variables.get(nombre_p, (8, False))
            self.copiar_bloque(m.direcciones[nombre_p], valor, tam[0] if tam[1] else None)
        return m

    def binaria(self, o: str, a, b, tipo: str):
        if isinstance(a, tuple) or isinstance(b, tuple):
            if o in ("==", "!="):
                return int((a == b) == (o == "=="))
            raise ErrorEjecucion("Operación aritmética con una función")
        real = tipo in REALES or isinstance(a, float) or isinstance(b, float)
        if o == "+":
            r = a + b
        elif o == "-":
            r = a - b
        elif o == "*":
            r = a * b
        elif o == "/":
            if b == 0:
                if real:
                    return math.copysign(math.inf, a) if a else math.nan
                raise ErrorEjecucion("División entera entre cero")
            r = a / b if real else division_entera(int(a), int(b))
        elif o == "%":
            if b == 0:
                raise ErrorEjecucion("Módulo entre cero")
            r = int(a) - int(b) * division_entera(int(a), int(b))
        elif o == "<<":
            r = int(a) << (int(b) & 63)
        elif o == ">>":
            r = int(a) >> (int(b) & 63)
        elif o == "&":
            r = int(a) & int(b)
        elif o == "|":
            r = int(a) | int(b)
        elif o == "^":
            r = int(a) ^ int(b)
        elif o == "<":
            return int(a < b)
        elif o == ">":
            return int(a > b)
        elif o == "<=":
            return int(a <= b)
        elif o == ">=":
            return int(a >= b)
        elif o == "==":
            return int(a == b)
        elif o == "!=":
            return int(a != b)
        else:
            raise ErrorEjecucion(f"Operador desconocido «{o}»")
        if real:
            return float(r)
        return ajustar(r, tipo or "long")

    # ------------------------------------------------------------ entrada
    def _saltar_espacios(self) -> None:
        while self.pos_entrada < len(self.entrada) and self.entrada[self.pos_entrada].isspace():
            self.pos_entrada += 1

    def _leer_token(self, patron: str) -> str | None:
        self._saltar_espacios()
        m = re.compile(patron).match(self.entrada, self.pos_entrada)
        if not m or not m.group(0):
            return None
        self.pos_entrada = m.end()
        return m.group(0)


BINARIOS = {"+", "-", "*", "/", "%", "<<", ">>", "&", "|", "^", "<", ">", "<=", ">=", "==", "!="}


# ==========================================================================
# Biblioteca estándar simulada
# ==========================================================================
def _formatear(vm: MaquinaVirtual, formato: str, args: list) -> str:
    resultado = []
    i = 0
    pos = 0
    for m in RE_FORMATO.finditer(formato):
        resultado.append(formato[pos:m.start()])
        pos = m.end()
        banderas, ancho, precision, _, conv = m.groups()
        if conv == "%":
            resultado.append("%")
            continue
        if ancho == "*":
            ancho = str(args[i] if i < len(args) else 0)
            i += 1
        if precision == "*":
            precision = str(args[i] if i < len(args) else 0)
            i += 1
        v = args[i] if i < len(args) else 0
        i += 1
        espec = "%" + (banderas or "") + (ancho or "") + (("." + precision) if precision is not None else "")
        try:
            if conv in "di":
                resultado.append((espec + "d") % int(v))
            elif conv == "u":
                resultado.append((espec + "d") % (int(v) & 0xFFFFFFFFFFFFFFFF if int(v) < 0 else int(v)))
            elif conv in "oxX":
                n = int(v)
                if n < 0:
                    n &= 0xFFFFFFFF
                resultado.append((espec + conv) % n)
            elif conv in "eEfFgG":
                resultado.append((espec + conv) % float(v))
            elif conv in "aA":
                resultado.append(float(v).hex())
            elif conv == "c":
                resultado.append((espec + "c") % chr(int(v) & 0xFF))
            elif conv == "s":
                texto = vm.leer_cadena(v) if isinstance(v, int) and v else "(null)"
                resultado.append((espec + "s") % texto)
            elif conv == "p":
                resultado.append(hex(v) if isinstance(v, int) else str(v))
        except (TypeError, ValueError):
            resultado.append("?")
    resultado.append(formato[pos:])
    return "".join(resultado)


def _printf(vm, args):
    texto = _formatear(vm, vm.leer_cadena(args[0]), args[1:])
    vm.escribir(texto)
    return len(texto)


def _fprintf(vm, args):
    texto = _formatear(vm, vm.leer_cadena(args[1]), args[2:])
    vm.escribir(texto)
    return len(texto)


def _sprintf(vm, args):
    texto = _formatear(vm, vm.leer_cadena(args[1]), args[2:])
    vm.escribir_cadena(args[0], texto)
    return len(texto)


def _snprintf(vm, args):
    texto = _formatear(vm, vm.leer_cadena(args[2]), args[3:])
    n = int(args[1])
    if n > 0:
        vm.escribir_cadena(args[0], texto[:n - 1])
    return len(texto)


def _scanf(vm, args):
    formato = vm.leer_cadena(args[0])
    asignados = 0
    i = 1
    pos = 0
    for m in RE_LECTURA.finditer(formato):
        literal = formato[pos:m.start()].strip()
        pos = m.end()
        if literal:
            vm._saltar_espacios()
            if vm.entrada.startswith(literal, vm.pos_entrada):
                vm.pos_entrada += len(literal)
        omitir, ancho, longitud, conv = m.groups()
        if conv == "%":
            continue
        if conv in "di":
            tok = vm._leer_token(r"[-+]?\d+")
            valor = int(tok) if tok is not None else None
        elif conv in "ouxX":
            tok = vm._leer_token(r"[-+]?[0-9a-fA-Fx]+")
            valor = int(tok, 16 if conv in "xX" else (8 if conv == "o" else 10)) if tok else None
        elif conv in "eEfFgGaA":
            tok = vm._leer_token(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
            valor = float(tok) if tok is not None else None
        elif conv == "s" or conv.startswith("["):
            tok = vm._leer_token(r"\S+" if conv == "s" else r"[^\n]+")
            if tok is not None and ancho:
                tok = tok[:int(ancho)]
            valor = tok
        elif conv == "c":
            if vm.pos_entrada < len(vm.entrada):
                valor = ord(vm.entrada[vm.pos_entrada])
                vm.pos_entrada += 1
            else:
                valor = None
        else:
            valor = None
        if valor is None:
            return asignados if asignados or vm.pos_entrada < len(vm.entrada) else -1
        if omitir:
            continue
        if i < len(args):
            destino = args[i]
            i += 1
            if isinstance(valor, str):
                vm.escribir_cadena(destino, valor)
            else:
                vm.memoria[destino] = valor
            asignados += 1
    return asignados


def _scanf_s(vm, args):
    """scanf_s (Visual Studio): después de cada %s, %c o %[ va el tamaño del búfer."""
    formato = vm.leer_cadena(args[0])
    limpios = [args[0]]
    i = 1
    for m in RE_LECTURA.finditer(formato):
        omitir, _, _, conv = m.groups()
        if conv == "%" or omitir:
            continue
        if i < len(args):
            limpios.append(args[i])
            i += 1
        if conv in "sc" or conv.startswith("["):
            i += 1
    return _scanf(vm, limpios)


def _qsort(vm, args):
    """qsort: ordena n bloques de «tam» bytes llamando a la función de comparación del programa."""
    import functools
    base, n, tam, comparar = int(args[0]), int(args[1]), int(args[2]), args[3]
    nombre = comparar[1] if isinstance(comparar, tuple) else comparar
    if nombre not in vm.funciones:
        raise ErrorEjecucion("qsort recibió una función de comparación no válida")
    bloques = [vm.bloque(base + i * tam, tam) for i in range(n)]
    temporal_a, temporal_b = vm.reservar(tam), vm.reservar(tam)

    def cmp(i: int, j: int) -> int:
        vm.copiar_bloque(temporal_a, bloques[i], tam)
        vm.copiar_bloque(temporal_b, bloques[j], tam)
        r = vm._ejecutar_funcion(nombre, [temporal_a, temporal_b])
        return int(r) if isinstance(r, (int, float)) else 0

    orden = sorted(range(n), key=functools.cmp_to_key(cmp))
    for destino, origen in enumerate(orden):
        vm.copiar_bloque(base + destino * tam, bloques[origen], tam)
    return 0


def _getchar(vm, args):
    if vm.pos_entrada < len(vm.entrada):
        c = vm.entrada[vm.pos_entrada]
        vm.pos_entrada += 1
        return ord(c)
    return -1


def _fgets(vm, args):
    destino, n = args[0], int(args[1])
    if vm.pos_entrada >= len(vm.entrada):
        return 0
    fin = vm.entrada.find("\n", vm.pos_entrada)
    linea = vm.entrada[vm.pos_entrada:] if fin < 0 else vm.entrada[vm.pos_entrada:fin + 1]
    linea = linea[:max(n - 1, 0)]
    vm.pos_entrada += len(linea)
    vm.escribir_cadena(destino, linea)
    return destino


def _puts(vm, args):
    vm.escribir(vm.leer_cadena(args[0]) + "\n")
    return 1


def _putchar(vm, args):
    vm.escribir(chr(int(args[0]) & 0xFF))
    return args[0]


def _strlen(vm, args):
    return len(vm.leer_cadena(args[0]))


def _strcpy(vm, args):
    vm.escribir_cadena(args[0], vm.leer_cadena(args[1]))
    return args[0]


def _strncpy(vm, args):
    texto = vm.leer_cadena(args[1])[:int(args[2])]
    for i in range(int(args[2])):
        vm.memoria[args[0] + i] = ord(texto[i]) if i < len(texto) else 0
    return args[0]


def _strcat(vm, args):
    vm.escribir_cadena(args[0], vm.leer_cadena(args[0]) + vm.leer_cadena(args[1]))
    return args[0]


def _strncat(vm, args):
    vm.escribir_cadena(args[0], vm.leer_cadena(args[0]) + vm.leer_cadena(args[1])[:int(args[2])])
    return args[0]


def _strcmp(vm, args):
    a, b = vm.leer_cadena(args[0]), vm.leer_cadena(args[1])
    return (a > b) - (a < b)


def _strncmp(vm, args):
    n = int(args[2])
    a, b = vm.leer_cadena(args[0])[:n], vm.leer_cadena(args[1])[:n]
    return (a > b) - (a < b)


def _strchr(vm, args):
    texto = vm.leer_cadena(args[0])
    c = chr(int(args[1]) & 0xFF)
    if c == "\0":
        return args[0] + len(texto)
    i = texto.find(c)
    return args[0] + i if i >= 0 else 0


def _strrchr(vm, args):
    texto = vm.leer_cadena(args[0])
    i = texto.rfind(chr(int(args[1]) & 0xFF))
    return args[0] + i if i >= 0 else 0


def _strstr(vm, args):
    texto = vm.leer_cadena(args[0])
    i = texto.find(vm.leer_cadena(args[1]))
    return args[0] + i if i >= 0 else 0


def _memset(vm, args):
    for i in range(int(args[2])):
        vm.memoria[args[0] + i] = int(args[1])
    return args[0]


def _memcpy(vm, args):
    datos = [vm.memoria.get(args[1] + i, 0) for i in range(int(args[2]))]
    for i, v in enumerate(datos):
        vm.memoria[args[0] + i] = v
    return args[0]


def _malloc(vm, args):
    return vm.reservar(int(args[0]))


def _calloc(vm, args):
    tam = int(args[0]) * int(args[1])
    d = vm.reservar(tam)
    for i in range(tam):
        vm.memoria[d + i] = 0
    return d


def _realloc(vm, args):
    nuevo = vm.reservar(int(args[1]))
    if args[0]:
        for i in range(int(args[1])):
            if args[0] + i in vm.memoria:
                vm.memoria[nuevo + i] = vm.memoria[args[0] + i]
    return nuevo


def _rand(vm, args):
    vm.semilla = (vm.semilla * 1103515245 + 12345) & 0x7FFFFFFF
    return vm.semilla


def _srand(vm, args):
    vm.semilla = int(args[0]) & 0x7FFFFFFF
    return 0


def _exit(vm, args):
    raise FinEjecucion(int(args[0]) if args else 0)


def _atoi(vm, args):
    m = re.match(r"\s*[-+]?\d+", vm.leer_cadena(args[0]))
    return int(m.group(0)) if m else 0


def _atof(vm, args):
    m = re.match(r"\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", vm.leer_cadena(args[0]))
    return float(m.group(0)) if m else 0.0


def _ctype(pred):
    return lambda vm, args: int(pred(chr(int(args[0]) & 0xFF))) if int(args[0]) >= 0 else 0


def _matematica(func):
    def envoltura(vm, args):
        try:
            return float(func(*[float(a) for a in args]))
        except (ValueError, OverflowError):
            return math.nan
    return envoltura


def _redondear(x: float) -> float:
    return float(math.floor(x + 0.5)) if x >= 0 else float(math.ceil(x - 0.5))


BIBLIOTECA = {
    "printf": _printf, "fprintf": _fprintf, "sprintf": _sprintf, "snprintf": _snprintf,
    "scanf": _scanf, "scanf_s": _scanf_s, "printf_s": _printf,
    "sprintf_s": lambda vm, a: _sprintf(vm, [a[0]] + a[2:]),
    "gets_s": lambda vm, a: _fgets(vm, [a[0], a[1]]),
    "strcpy_s": lambda vm, a: (_strcpy(vm, [a[0], a[2]]), 0)[1],
    "strcat_s": lambda vm, a: (_strcat(vm, [a[0], a[2]]), 0)[1],
    "puts": _puts, "putchar": _putchar, "getchar": _getchar,
    "fgets": _fgets, "gets": lambda vm, a: _fgets(vm, [a[0], 1 << 16]),
    "fputs": lambda vm, a: (vm.escribir(vm.leer_cadena(a[0])), 1)[1],
    "fputc": _putchar, "putc": _putchar, "fgetc": _getchar, "getc": _getchar,
    "fflush": lambda vm, a: 0, "fscanf": lambda vm, a: _scanf(vm, a[1:]),
    "strlen": _strlen, "strcpy": _strcpy, "strncpy": _strncpy, "strcat": _strcat,
    "strncat": _strncat, "strcmp": _strcmp, "strncmp": _strncmp, "strchr": _strchr,
    "strrchr": _strrchr, "strstr": _strstr, "memset": _memset, "memcpy": _memcpy,
    "memmove": _memcpy,
    "qsort": _qsort,
    "malloc": _malloc, "calloc": _calloc, "realloc": _realloc, "free": lambda vm, a: 0,
    "exit": _exit, "abort": lambda vm, a: _exit(vm, [134]),
    "rand": _rand, "srand": _srand, "time": lambda vm, a: 1_700_000_000, "clock": lambda vm, a: 0,
    "abs": lambda vm, a: abs(int(a[0])), "labs": lambda vm, a: abs(int(a[0])),
    "atoi": _atoi, "atol": _atoi, "atof": _atof,
    "toupper": lambda vm, a: ord(chr(int(a[0]) & 0xFF).upper()) if 0 <= int(a[0]) < 128 else int(a[0]),
    "tolower": lambda vm, a: ord(chr(int(a[0]) & 0xFF).lower()) if 0 <= int(a[0]) < 128 else int(a[0]),
    "isdigit": _ctype(str.isdigit), "isalpha": _ctype(lambda c: c.isascii() and c.isalpha()),
    "isalnum": _ctype(lambda c: c.isascii() and c.isalnum()), "isspace": _ctype(lambda c: c in " \t\n\r\f\v"),
    "isupper": _ctype(lambda c: "A" <= c <= "Z"), "islower": _ctype(lambda c: "a" <= c <= "z"),
    "ispunct": _ctype(lambda c: c.isascii() and not c.isalnum() and c.isprintable() and c != " "),
    "isxdigit": _ctype(lambda c: c in "0123456789abcdefABCDEF"),
    "isprint": _ctype(lambda c: " " <= c <= "~"),
    "sqrt": _matematica(math.sqrt), "pow": _matematica(math.pow), "fabs": _matematica(math.fabs),
    "sin": _matematica(math.sin), "cos": _matematica(math.cos), "tan": _matematica(math.tan),
    "asin": _matematica(math.asin), "acos": _matematica(math.acos), "atan": _matematica(math.atan),
    "atan2": _matematica(math.atan2), "exp": _matematica(math.exp), "log": _matematica(math.log),
    "log10": _matematica(math.log10), "log2": _matematica(math.log2), "floor": _matematica(math.floor),
    "ceil": _matematica(math.ceil), "round": _matematica(_redondear), "trunc": _matematica(math.trunc),
    "fmod": _matematica(math.fmod), "hypot": _matematica(math.hypot), "cbrt": _matematica(lambda x: math.copysign(abs(x) ** (1 / 3), x)),
    "sqrtf": _matematica(math.sqrt), "powf": _matematica(math.pow), "fabsf": _matematica(math.fabs),
    "system": lambda vm, a: 0, "getch": lambda vm, a: _getchar(vm, a), "_getch": lambda vm, a: _getchar(vm, a),
    "getche": lambda vm, a: _getchar(vm, a),
    "setlocale": lambda vm, a: 0, "Sleep": lambda vm, a: 0, "sleep": lambda vm, a: 0,
    "usleep": lambda vm, a: 0, "clrscr": lambda vm, a: 0, "gotoxy": lambda vm, a: 0,
    "assert": lambda vm, a: 0 if a and a[0] else _exit(vm, [134]),
    "perror": lambda vm, a: (vm.escribir(vm.leer_cadena(a[0]) + "\n"), 0)[1],
}


def ejecutar(funciones: list[FuncionIR], globales: dict, entrada: str = "",
             limite: int = 3_000_000) -> dict:
    return MaquinaVirtual(funciones, globales, entrada, limite).ejecutar()
