"""
Inicializadores de agregados (arreglos y estructuras).

C permite escribir los inicializadores con todas las llaves
    int m[2][3] = {{1, 2, 3}, {4, 5, 6}};
o «aplanados», omitiendo las llaves interiores (elisión de llaves, C11 §6.7.9):
    int m[2][3] = {1, 2, 3, 4, 5, 6};
    struct Grupo g = {0};
y con designadores:
    struct Punto p = {.y = 2, .x = 1};     int v[10] = {[3] = 7};

Este módulo recorre una lista de inicializadores y la convierte en una lista
plana de «hojas» (desplazamiento en bytes, tipo, expresión). La usan tanto el
análisis semántico (para verificar cada valor) como el generador de código
(para emitir una asignación por hoja).
"""
from __future__ import annotations

from typing import Callable, Optional

from .arbol import Nodo
from .tipos import Tipo, TipoArreglo, TipoBasico, TipoStruct, tamano_de, compatibles

Hoja = tuple[int, Tipo, Nodo]


def es_arreglo_de_char(t: Tipo) -> bool:
    t = t.sin_calificar()
    if not isinstance(t, TipoArreglo):
        return False
    b = t.base.sin_calificar()
    return isinstance(b, TipoBasico) and b.nombre == "char"


class Aplanador:
    def __init__(self, tipo_de: Callable[[Nodo], Optional[Tipo]],
                 indice_de: Callable[[Nodo], Optional[int]]):
        self.tipo_de = tipo_de          # tipo de una expresión (la analiza si hace falta)
        self.indice_de = indice_de      # valor constante de un designador [n]
        self.hojas: list[Hoja] = []
        self.avisos: list[tuple[Nodo, str, str]] = []   # (nodo, severidad, mensaje)

    def aplanar(self, t: Tipo, lista: Nodo) -> list[Hoja]:
        self._lista(t, lista, 0, tope=True)
        return self.hojas

    # ------------------------------------------------------------------
    def _lista(self, t: Tipo, lista: Nodo, base: int, tope: bool = False) -> None:
        """Una lista entre llaves que inicializa el objeto de tipo t."""
        elementos = lista.elementos
        cursor = [0]
        self._llenar(t, elementos, cursor, base, tope=True, superior=tope)
        if cursor[0] < len(elementos):
            sobrante = elementos[cursor[0]]
            self.avisos.append((sobrante, "advertencia",
                                f"Hay más inicializadores de los que caben en «{t}»; los sobrantes se ignoran"))

    def _directo(self, st: Tipo, e: Nodo) -> bool:
        """¿La expresión inicializa el subobjeto completo, sin elisión de llaves?"""
        s = st.sin_calificar()
        if not (s.es_arreglo or s.es_struct):
            return True
        if e.clase == "Cadena" and es_arreglo_de_char(s):
            return True
        if s.es_struct:
            te = self.tipo_de(e)
            return te is not None and te.sin_calificar().es_struct and compatibles(te, s)
        return False

    def _elemento(self, st: Tipo, elementos: list[Nodo], cursor: list[int], desp: int) -> None:
        e = elementos[cursor[0]]
        if e.clase == "ListaInicializadores":
            cursor[0] += 1
            self._lista(st, e, desp)
        elif self._directo(st, e):
            cursor[0] += 1
            self.hojas.append((desp, st, e))
        else:
            self._llenar(st, elementos, cursor, desp, tope=False)

    def _designado(self, st: Tipo, valor: Nodo, desp: int) -> None:
        if valor.clase == "ListaInicializadores":
            self._lista(st, valor, desp)
        elif self._directo(st, valor):
            self.hojas.append((desp, st, valor))
        else:
            self._llenar(st, [valor], [0], desp, tope=False)

    def _llenar(self, t: Tipo, elementos: list[Nodo], cursor: list[int], base: int,
                tope: bool, superior: bool = False) -> None:
        t = t.sin_calificar()
        if isinstance(t, TipoArreglo):
            tam = tamano_de(t.base) or 1
            i = 0
            maximo = 0
            while cursor[0] < len(elementos):
                e = elementos[cursor[0]]
                if e.clase == "Designado":
                    if not tope or e.get("indice") is None:
                        break
                    cursor[0] += 1
                    indice = self.indice_de(e.indice)
                    if indice is None or indice < 0:
                        self.avisos.append((e, "error", "El designador [ ] requiere un índice entero constante"))
                        continue
                    i = indice
                    if t.tamano is not None and i >= t.tamano:
                        self.avisos.append((e, "error", f"El designador [{i}] está fuera del arreglo de "
                                                         f"{t.tamano} elementos"))
                        continue
                    self._designado(t.base, e.valor, base + i * tam)
                    i += 1
                    maximo = max(maximo, i)
                    continue
                if t.tamano is not None and i >= t.tamano:
                    break
                self._elemento(t.base, elementos, cursor, base + i * tam)
                i += 1
                maximo = max(maximo, i)
            if superior and t.tamano is None:
                t.tamano = maximo
        elif isinstance(t, TipoStruct):
            if not t.completo:
                cursor[0] = len(elementos)
                return
            campos = [c for c in t.campos if c.nombre is not None or c.tipo.es_struct]
            k = 0
            while cursor[0] < len(elementos):
                e = elementos[cursor[0]]
                if e.clase == "Designado":
                    if not tope or not e.get("campo"):
                        break
                    cursor[0] += 1
                    c = t.campo(e.campo)
                    if c is None:
                        self.avisos.append((e, "error", f"«{t}» no tiene un miembro llamado «{e.campo}»"))
                        self.tipo_de(e.valor)
                        continue
                    self._designado(c.tipo, e.valor, base + c.desplazamiento)
                    k = campos.index(c) + 1 if c in campos else k + 1
                    if t.es_union:
                        break
                    continue
                if k >= len(campos):
                    break
                c = campos[k]
                self._elemento(c.tipo, elementos, cursor, base + c.desplazamiento)
                k += 1
                if t.es_union:
                    break
        else:
            if cursor[0] < len(elementos):
                self._elemento(t, elementos, cursor, base)
