"""
Diagnósticos del compilador.

Todas las fases (léxica, preprocesador, sintáctica, semántica y generación de
código) reportan sus hallazgos con la misma estructura, de modo que la interfaz
pueda mostrarlos juntos, ordenarlos por línea y enlazarlos con el editor.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


ERROR = "error"
ADVERTENCIA = "advertencia"
NOTA = "nota"


@dataclass
class Diagnostico:
    fase: str          # léxica | preprocesador | sintáctica | semántica | código intermedio
    severidad: str     # error | advertencia | nota
    mensaje: str
    linea: int
    columna: int
    sugerencia: str = ""

    def a_dict(self) -> dict:
        return asdict(self)


class ColectorDiagnosticos:
    """Acumula diagnósticos de todas las fases y evita duplicados exactos."""

    def __init__(self) -> None:
        self.lista: list[Diagnostico] = []
        self._vistos: set[tuple] = set()

    def agregar(self, fase: str, severidad: str, mensaje: str,
                linea: int, columna: int, sugerencia: str = "") -> None:
        clave = (fase, severidad, mensaje, linea, columna)
        if clave in self._vistos:
            return
        self._vistos.add(clave)
        self.lista.append(Diagnostico(fase, severidad, mensaje, linea, columna, sugerencia))

    def error(self, fase, mensaje, linea, columna, sugerencia=""):
        self.agregar(fase, ERROR, mensaje, linea, columna, sugerencia)

    def advertencia(self, fase, mensaje, linea, columna, sugerencia=""):
        self.agregar(fase, ADVERTENCIA, mensaje, linea, columna, sugerencia)

    def nota(self, fase, mensaje, linea, columna, sugerencia=""):
        self.agregar(fase, NOTA, mensaje, linea, columna, sugerencia)

    def de_fase(self, fase: str) -> list[Diagnostico]:
        return [d for d in self.lista if d.fase == fase]

    def cuenta(self, fase: str | None = None, severidad: str | None = None) -> int:
        return sum(1 for d in self.lista
                   if (fase is None or d.fase == fase)
                   and (severidad is None or d.severidad == severidad))

    def ordenados(self) -> list[Diagnostico]:
        orden = {ERROR: 0, ADVERTENCIA: 1, NOTA: 2}
        return sorted(self.lista, key=lambda d: (d.linea, d.columna, orden.get(d.severidad, 3)))
