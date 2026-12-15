"""
Fase 5 · Optimización del código intermedio.

Optimizaciones independientes de la máquina, aplicadas en rondas hasta que
ninguna produce cambios (punto fijo):

Locales (dentro de cada bloque básico):
  * Propagación de constantes   x = 5; y = x + 1   →   y = 5 + 1
  * Propagación de copias       x = y; z = x * 2   →   z = y * 2
  * Plegado de constantes       y = 5 + 1          →   y = 6
  * Simplificación algebraica   x + 0, x * 1, x - x, x * 0
  * Reducción de fuerza         x * 2 → x + x;  x * 8 → x << 3
  * Subexpresiones comunes      t1 = a + b; t2 = a + b   →   t2 = t1

Globales (sobre el grafo de flujo de control):
  * Subexpresiones comunes globales mediante el análisis de expresiones disponibles
    (flujo de datos hacia adelante, con intersección en los puntos de unión).
  * Plegado de saltos condicionales con condición constante.
  * Eliminación de código inalcanzable (bloques sin camino desde la entrada).
  * Optimización de saltos: salto a salto, salto a la instrucción siguiente,
    inversión de «if … goto L1; goto L2; L1:».
  * Eliminación de código muerto mediante análisis de variables vivas
    (análisis de flujo de datos hacia atrás, iterativo):
        sal[B] = ∪ ent[S] para cada sucesor S de B
        ent[B] = uso[B] ∪ (sal[B] − def[B])

Solo se eliminan o reescriben asignaciones a «variables seguras»:
temporales y variables locales escalares cuya dirección nunca se toma. Las
globales y las variables con alias (&x) se tratan de forma conservadora,
porque una llamada o una escritura *p = … podría modificarlas.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .intermedio import (Cuadrupla, FuncionIR, OPERADORES_BINARIOS, RELACIONALES, INVERSO,
                         es_constante, es_variable, valor_de, constante)
from .semantico import plegar_binaria, ajustar_entero
from .tipos import TipoBasico

PUROS = OPERADORES_BINARIOS | {"menos", "!", "~", "cast"}
CONMUTATIVOS = {"+", "*", "&", "|", "^", "==", "!="}
SALTOS = {"goto", "if", "ifFalse"}
ELIMINABLES = PUROS | {"=", "dir", "deref", "[]"}
REALES = {"double", "float", "long double"}

T_PROP_CONST = "Propagación de constantes"
T_PROP_COPIA = "Propagación de copias"
T_PLEGADO = "Plegado de constantes"
T_ALGEBRA = "Simplificación algebraica"
T_FUERZA = "Reducción de fuerza"
T_SUBEXPR = "Eliminación de subexpresiones comunes"
T_SALTO_CONST = "Plegado de saltos condicionales"
T_INALCANZABLE = "Eliminación de código inalcanzable"
T_SALTOS = "Optimización de saltos"
T_MUERTO = "Eliminación de código muerto"


def tipo_basico(nombre: str) -> TipoBasico:
    sin_signo = nombre.startswith("unsigned ")
    base = nombre.replace("unsigned ", "").replace("const ", "").strip()
    if base in ("ptr", ""):
        base = "long"
    if base not in ("_Bool", "char", "short", "int", "long", "long long", "float", "double", "long double"):
        base = "int"
    return TipoBasico(base, sin_signo)


def usos(q: Cuadrupla) -> list[str]:
    """Variables que lee la instrucción."""
    o = q.op
    if o in ("label", "goto", "func", "endfunc", "dir"):
        candidatos = []
    elif o == "=" or o in ("menos", "!", "~", "cast", "deref", "param", "return"):
        candidatos = [q.arg1]
    elif o in OPERADORES_BINARIOS or o in ("if", "ifFalse"):
        candidatos = [q.arg1, q.arg2]
    elif o == "deref=":
        candidatos = [q.res, q.arg1]
    elif o == "[]":
        candidatos = [q.arg1, q.arg2]
    elif o == "[]=":
        candidatos = [q.res, q.arg1, q.arg2]
    elif o == "call":
        candidatos = [q.arg1]
    else:
        candidatos = [q.arg1, q.arg2]
    return [c for c in candidatos if es_variable(c)]


def definicion(q: Cuadrupla) -> str | None:
    if q.op in ("=", "dir", "deref", "[]", "call") or q.op in PUROS:
        return q.res
    return None


def campos_sustituibles(q: Cuadrupla) -> list[str]:
    o = q.op
    if o in ("=", "menos", "!", "~", "cast", "param", "return"):
        return ["arg1"]
    if o in OPERADORES_BINARIOS or o in ("if", "ifFalse"):
        return ["arg1", "arg2"]
    if o == "deref":
        return ["arg1"]
    if o == "deref=":
        return ["arg1", "res"]
    if o == "[]":
        return ["arg2"]
    if o == "[]=":
        return ["arg1", "arg2"]
    return []


@dataclass
class Bloque:
    id: int
    instrucciones: list[Cuadrupla]
    sucesores: list[int] = field(default_factory=list)

    @property
    def etiquetas(self) -> list[str]:
        return [q.res for q in self.instrucciones if q.op == "label"]


def construir_bloques(lista: list[Cuadrupla]) -> list[Bloque]:
    """Particiona en bloques básicos con el algoritmo de los «líderes»."""
    lideres = {0} if lista else set()
    for i, q in enumerate(lista):
        if q.op == "label":
            # Etiquetas consecutivas pertenecen al mismo líder.
            if i == 0 or lista[i - 1].op != "label":
                lideres.add(i)
        if q.op in SALTOS or q.op == "return":
            if i + 1 < len(lista):
                lideres.add(i + 1)
    orden = sorted(lideres)
    bloques: list[Bloque] = []
    for k, inicio in enumerate(orden):
        fin = orden[k + 1] if k + 1 < len(orden) else len(lista)
        bloques.append(Bloque(k, lista[inicio:fin]))
    indice_etiqueta = {}
    for b in bloques:
        for e in b.etiquetas:
            indice_etiqueta[e] = b.id
    for b in bloques:
        ultima = b.instrucciones[-1] if b.instrucciones else None
        siguiente = b.id + 1 if b.id + 1 < len(bloques) else None
        if ultima is None:
            if siguiente is not None:
                b.sucesores.append(siguiente)
            continue
        if ultima.op == "goto":
            if ultima.res in indice_etiqueta:
                b.sucesores.append(indice_etiqueta[ultima.res])
        elif ultima.op in ("if", "ifFalse"):
            if ultima.res in indice_etiqueta:
                b.sucesores.append(indice_etiqueta[ultima.res])
            if siguiente is not None and siguiente not in b.sucesores:
                b.sucesores.append(siguiente)
        elif ultima.op == "return":
            pass
        elif siguiente is not None:
            b.sucesores.append(siguiente)
    return bloques


def aplanar(bloques: list[Bloque]) -> list[Cuadrupla]:
    return [q for b in bloques for q in b.instrucciones]


class Optimizador:
    def __init__(self, f: FuncionIR):
        self.f = f
        self.registro: list[dict] = []

    def log(self, tecnica: str, antes: str, despues: str, linea: int) -> None:
        self.registro.append({"tecnica": tecnica, "funcion": self.f.nombre, "linea": linea,
                              "antes": antes, "despues": despues})

    def segura(self, v: str | None) -> bool:
        return v in self.f.seguras

    # ================================================================ conducción
    def optimizar(self) -> list[Cuadrupla]:
        lista = [q.copia() for q in self.f.instrucciones]
        cabecera = [q for q in lista[:1] if q.op == "func"]
        pie = [q for q in lista[-1:] if q.op == "endfunc"]
        cuerpo = lista[len(cabecera):len(lista) - len(pie)]
        for _ in range(12):
            cambio = False
            bloques = construir_bloques(cuerpo)
            for b in bloques:
                nuevas, c = self.optimizar_bloque(b.instrucciones)
                b.instrucciones = nuevas
                cambio |= c
            cuerpo = aplanar(bloques)
            cuerpo, c = self.subexpresiones_globales(cuerpo)
            cambio |= c
            cuerpo, c = self.optimizar_saltos(cuerpo)
            cambio |= c
            cuerpo, c = self.eliminar_inalcanzable(cuerpo)
            cambio |= c
            cuerpo, c = self.eliminar_codigo_muerto(cuerpo)
            cambio |= c
            if not cambio:
                break
        return cabecera + cuerpo + pie

    # ================================================================ optimización local
    def optimizar_bloque(self, instrucciones: list[Cuadrupla]) -> tuple[list[Cuadrupla], bool]:
        constantes: dict[str, str] = {}
        copias: dict[str, str] = {}
        disponibles: dict[tuple, str] = {}
        salida: list[Cuadrupla] = []
        cambio = False

        for q in instrucciones:
            # 1. Sustitución de operandos por constantes o copias conocidas
            antes = q.texto()
            tecnica = None
            for campo in campos_sustituibles(q):
                v = getattr(q, campo)
                if v in constantes:
                    setattr(q, campo, constantes[v])
                    tecnica = tecnica or T_PROP_CONST
                elif v in copias:
                    setattr(q, campo, copias[v])
                    tecnica = tecnica or T_PROP_COPIA
            if tecnica:
                self.log(tecnica, antes, q.texto(), q.linea)
                cambio = True

            # 2. Plegado y simplificación
            q, c = self.simplificar(q)
            cambio |= c
            if q is None:
                continue

            # 3. Subexpresiones comunes
            clave = None
            if q.op in PUROS and q.res:
                a, b = q.arg1, q.arg2
                if q.op in CONMUTATIVOS and a is not None and b is not None and a > b:
                    a, b = b, a
                clave = (q.op, a, b, q.rel)
                previo = disponibles.get(clave)
                if previo is not None and previo != q.res:
                    antes = q.texto()
                    q.op, q.arg1, q.arg2 = "=", previo, None
                    self.log(T_SUBEXPR, antes, q.texto(), q.linea)
                    cambio = True
                    clave = None

            # 4. Actualización de los hechos conocidos
            d = definicion(q)
            if d:
                constantes.pop(d, None)
                copias = {k: v for k, v in copias.items() if k != d and v != d}
                disponibles = {k: v for k, v in disponibles.items() if v != d and d not in (k[1], k[2])}
                if q.op == "=":
                    if es_constante(q.arg1):
                        constantes[d] = q.arg1
                    elif es_variable(q.arg1) and q.arg1 != d:
                        copias[d] = q.arg1
                elif clave is not None and d not in (q.arg1, q.arg2):
                    disponibles[clave] = d

            # 5. Efectos secundarios: llamadas y escrituras indirectas pueden cambiar memoria
            if q.op in ("call", "deref=", "[]="):
                constantes = {k: v for k, v in constantes.items() if self.segura(k)}
                copias = {k: v for k, v in copias.items() if self.segura(k) and self.segura(v)}
                disponibles = {k: v for k, v in disponibles.items()
                               if self.segura(v) and all(self.segura(x) or not es_variable(x)
                                                         for x in (k[1], k[2]))}
            salida.append(q)
        return salida, cambio

    def simplificar(self, q: Cuadrupla) -> tuple[Cuadrupla | None, bool]:
        o = q.op
        a, b = q.arg1, q.arg2
        real = q.tipo in REALES
        antes = q.texto()

        # Saltos condicionales con operandos constantes
        if o in ("if", "ifFalse"):
            if q.rel and es_constante(a) and es_constante(b):
                valor = plegar_binaria(q.rel, valor_de(a), valor_de(b), tipo_basico("double"))
            elif not q.rel and es_constante(a):
                valor = valor_de(a) != 0
            else:
                return q, False
            if valor is None:
                return q, False
            salta = bool(valor) if o == "if" else not bool(valor)
            if salta:
                nuevo = Cuadrupla("goto", res=q.res, linea=q.linea)
                self.log(T_SALTO_CONST, antes, nuevo.texto(), q.linea)
                return nuevo, True
            self.log(T_SALTO_CONST, antes, "(se elimina: la condición nunca se cumple)", q.linea)
            return None, True

        # Plegado de constantes
        if o in OPERADORES_BINARIOS and es_constante(a) and es_constante(b):
            tipo = tipo_basico(q.tipo or "int")
            va, vb = valor_de(a), valor_de(b)
            if not real and (isinstance(va, float) or isinstance(vb, float)) and o not in RELACIONALES:
                return q, False
            v = plegar_binaria(o, va, vb, tipo)
            if v is not None:
                q.op, q.arg1, q.arg2 = "=", constante(v), None
                self.log(T_PLEGADO, antes, q.texto(), q.linea)
                return q, True
            return q, False
        if o in ("menos", "!", "~", "cast") and es_constante(a):
            va = valor_de(a)
            v = None
            if o == "menos":
                v = -va if isinstance(va, float) else ajustar_entero(-va, tipo_basico(q.tipo or "int"))
            elif o == "!":
                v = int(not va)
            elif o == "~" and isinstance(va, int):
                v = ajustar_entero(~va, tipo_basico(q.tipo or "int"))
            elif o == "cast":
                destino = tipo_basico(b or "int")
                v = float(va) if destino.es_real else ajustar_entero(int(va), destino)
            if v is not None:
                q.op, q.arg1, q.arg2 = "=", constante(v), None
                self.log(T_PLEGADO, antes, q.texto(), q.linea)
                return q, True
            return q, False

        # Simplificación algebraica y reducción de fuerza
        if o in OPERADORES_BINARIOS and o not in RELACIONALES:
            vb = valor_de(b) if es_constante(b) else None
            va = valor_de(a) if es_constante(a) else None

            def copia(x: str, tecnica: str = T_ALGEBRA):
                q.op, q.arg1, q.arg2 = "=", x, None
                self.log(tecnica, antes, q.texto(), q.linea)
                return q, True

            if o in ("+", "|", "^") and vb == 0:
                return copia(a)
            if o in ("+", "|", "^") and va == 0:
                return copia(b)
            if o in ("-", "<<", ">>") and vb == 0:
                return copia(a)
            if o == "*" and vb == 1:
                return copia(a)
            if o == "*" and va == 1:
                return copia(b)
            if o == "/" and vb == 1:
                return copia(a)
            if not real:
                if o == "*" and (vb == 0 or va == 0):
                    return copia("0")
                if o == "-" and a == b and es_variable(a):
                    return copia("0")
                if o == "&" and (vb == 0 or va == 0):
                    return copia("0")
                if o == "%" and vb == 1:
                    return copia("0")
                if o == "*" and isinstance(vb, int) and vb > 1 or o == "*" and isinstance(va, int) and va > 1:
                    x, k = (a, vb) if isinstance(vb, int) and vb > 1 else (b, va)
                    if k == 2 and es_variable(x):
                        q.op, q.arg1, q.arg2 = "+", x, x
                        self.log(T_FUERZA, antes, q.texto(), q.linea)
                        return q, True
                    if k & (k - 1) == 0 and es_variable(x):
                        q.op, q.arg1, q.arg2 = "<<", x, constante(k.bit_length() - 1)
                        self.log(T_FUERZA, antes, q.texto(), q.linea)
                        return q, True
        return q, False

    # ================================================================ subexpresiones comunes globales
    @staticmethod
    def _clave(q: Cuadrupla):
        if q.op not in PUROS or not q.res:
            return None
        a, b = q.arg1, q.arg2
        if q.op in CONMUTATIVOS and a is not None and b is not None and a > b:
            a, b = b, a
        if q.res in (a, b):
            return None
        return (q.op, a, b, q.rel)

    def _transferir(self, q: Cuadrupla, disponibles: set) -> set:
        """Efecto de una instrucción sobre el conjunto de pares (expresión, variable que la guarda)."""
        if q.op in ("call", "deref=", "[]="):
            disponibles = {(k, h) for (k, h) in disponibles
                           if self.segura(h) and all(self.segura(x) or not es_variable(x) for x in (k[1], k[2]))}
        d = definicion(q)
        if d:
            disponibles = {(k, h) for (k, h) in disponibles if h != d and d not in (k[1], k[2])}
            k = self._clave(q)
            if k is not None:
                disponibles.add((k, d))
            elif q.op == "=" and es_variable(q.arg1):
                # d = h copia el valor: d también guarda las expresiones que guarda h
                disponibles |= {(k2, d) for (k2, h) in disponibles if h == q.arg1 and d not in (k2[1], k2[2])}
        return disponibles

    def subexpresiones_globales(self, lista: list[Cuadrupla]) -> tuple[list[Cuadrupla], bool]:
        """Análisis de expresiones disponibles (hacia adelante, intersección):
            ent[B] = ∩ sal[P] para cada predecesor P      sal[B] = gen[B] ∪ (ent[B] − kill[B])
        Los hechos son pares (expresión, variable que contiene su valor), así una expresión
        recalculada puede sustituirse por una copia de esa variable."""
        bloques = construir_bloques(lista)
        if len(bloques) < 2:
            return lista, False
        predecesores: dict[int, list[int]] = {b.id: [] for b in bloques}
        for b in bloques:
            for x in b.sucesores:
                predecesores[x].append(b.id)
        universo = set()
        for q in lista:
            k = self._clave(q)
            if k is not None:
                universo.add((k, q.res))
        if not universo:
            return lista, False
        salida = {b.id: set(universo) for b in bloques}
        entrada: dict[int, set] = {}
        cambio_flujo = True
        while cambio_flujo:
            cambio_flujo = False
            for b in bloques:
                preds = predecesores[b.id]
                ent = set() if b.id == 0 or not preds else set.intersection(*(salida[p] for p in preds))
                entrada[b.id] = ent
                actual = ent
                for q in b.instrucciones:
                    actual = self._transferir(q, actual)
                if actual != salida[b.id]:
                    salida[b.id] = actual
                    cambio_flujo = True
        cambio = False
        for b in bloques:
            disponibles = entrada[b.id]
            for q in b.instrucciones:
                k = self._clave(q)
                if k is not None:
                    guardas = sorted(h for (kk, h) in disponibles if kk == k and h != q.res)
                    if guardas:
                        antes = q.texto()
                        q.op, q.arg1, q.arg2, q.rel = "=", guardas[0], None, ""
                        self.log(T_SUBEXPR, antes, q.texto() + "   (global: expresión disponible)", q.linea)
                        cambio = True
                disponibles = self._transferir(q, disponibles)
        return aplanar(bloques), cambio

    # ================================================================ saltos
    def optimizar_saltos(self, lista: list[Cuadrupla]) -> tuple[list[Cuadrupla], bool]:
        cambio = False
        # Salto a salto: si L: goto M, todo salto a L puede ir directo a M.
        reenvio: dict[str, str] = {}
        for i, q in enumerate(lista):
            if q.op == "label":
                j = i + 1
                while j < len(lista) and lista[j].op == "label":
                    j += 1
                if j < len(lista) and lista[j].op == "goto" and lista[j].res != q.res:
                    reenvio[q.res] = lista[j].res
        for q in lista:
            if q.op in SALTOS and q.res in reenvio:
                destino = q.res
                vistos = {destino}
                while destino in reenvio and reenvio[destino] not in vistos:
                    destino = reenvio[destino]
                    vistos.add(destino)
                if destino != q.res:
                    antes = q.texto()
                    q.res = destino
                    self.log(T_SALTOS, antes, q.texto() + "   (salto a salto)", q.linea)
                    cambio = True

        # if c goto L1; goto L2; L1:  →  ifFalse c goto L2; L1:
        i = 0
        while i + 2 < len(lista):
            a, b, c = lista[i], lista[i + 1], lista[i + 2]
            if a.op in ("if", "ifFalse") and b.op == "goto" and c.op == "label" and a.res == c.res:
                antes = f"{a.texto()}; {b.texto()}"
                a.op = "ifFalse" if a.op == "if" else "if"
                a.res = b.res
                del lista[i + 1]
                self.log(T_SALTOS, antes, a.texto() + "   (inversión de la condición)", a.linea)
                cambio = True
            i += 1

        # goto L inmediatamente seguido de L:
        resultado: list[Cuadrupla] = []
        for i, q in enumerate(lista):
            if q.op in SALTOS:
                j = i + 1
                etiquetas = set()
                while j < len(lista) and lista[j].op == "label":
                    etiquetas.add(lista[j].res)
                    j += 1
                if q.res in etiquetas:
                    self.log(T_SALTOS, q.texto(), "(se elimina: salta a la instrucción siguiente)", q.linea)
                    cambio = True
                    continue
            resultado.append(q)
        lista = resultado

        # Etiquetas que ya nadie usa
        usadas = {q.res for q in lista if q.op in SALTOS}
        filtrada = [q for q in lista if q.op != "label" or q.res in usadas]
        if len(filtrada) != len(lista):
            cambio = True
        return filtrada, cambio

    # ================================================================ código inalcanzable
    def eliminar_inalcanzable(self, lista: list[Cuadrupla]) -> tuple[list[Cuadrupla], bool]:
        bloques = construir_bloques(lista)
        if not bloques:
            return lista, False
        alcanzados = set()
        pila = [0]
        while pila:
            b = pila.pop()
            if b in alcanzados:
                continue
            alcanzados.add(b)
            pila.extend(bloques[b].sucesores)
        cambio = False
        for b in bloques:
            if b.id not in alcanzados:
                reales = [q for q in b.instrucciones if q.op != "label"]
                if reales:
                    texto = "; ".join(q.texto() for q in reales[:3]) + ("; …" if len(reales) > 3 else "")
                    self.log(T_INALCANZABLE, texto, f"(se eliminan {len(reales)} instrucción(es) "
                                                    f"sin camino desde la entrada)", reales[0].linea)
                    cambio = True
        return aplanar([b for b in bloques if b.id in alcanzados]), cambio

    # ================================================================ código muerto
    def eliminar_codigo_muerto(self, lista: list[Cuadrupla]) -> tuple[list[Cuadrupla], bool]:
        bloques = construir_bloques(lista)
        if not bloques:
            return lista, False
        uso: list[set[str]] = []
        defs: list[set[str]] = []
        for b in bloques:
            u: set[str] = set()
            d: set[str] = set()
            for q in b.instrucciones:
                for v in usos(q):
                    if v not in d:
                        u.add(v)
                x = definicion(q)
                if x:
                    d.add(x)
            uso.append(u)
            defs.append(d)
        entrada = [set() for _ in bloques]
        salida = [set() for _ in bloques]
        cambio_flujo = True
        while cambio_flujo:
            cambio_flujo = False
            for b in reversed(bloques):
                nueva_salida = set().union(*(entrada[s] for s in b.sucesores)) if b.sucesores else set()
                nueva_entrada = uso[b.id] | (nueva_salida - defs[b.id])
                if nueva_salida != salida[b.id] or nueva_entrada != entrada[b.id]:
                    salida[b.id], entrada[b.id] = nueva_salida, nueva_entrada
                    cambio_flujo = True

        cambio = False
        for b in bloques:
            vivas = set(salida[b.id])
            nuevas: list[Cuadrupla] = []
            for q in reversed(b.instrucciones):
                d = definicion(q)
                if d and self.segura(d) and d not in vivas:
                    if q.op in ELIMINABLES:
                        self.log(T_MUERTO, q.texto(), f"(se elimina: «{d}» no se usa después)", q.linea)
                        cambio = True
                        continue
                    if q.op == "call":
                        antes = q.texto()
                        q.res = None
                        self.log(T_MUERTO, antes, q.texto() + "   (el resultado no se usa)", q.linea)
                        cambio = True
                if d:
                    vivas.discard(d)
                vivas.update(usos(q))
                nuevas.append(q)
            b.instrucciones = list(reversed(nuevas))
        return aplanar(bloques), cambio


def describir_bloques(instrucciones: list[Cuadrupla]) -> list[dict]:
    """Bloques básicos y aristas del grafo de flujo para la interfaz."""
    cuerpo = [q for q in instrucciones if q.op not in ("func", "endfunc")]
    bloques = construir_bloques(cuerpo)
    return [{
        "id": f"B{b.id + 1}",
        "etiquetas": b.etiquetas,
        "instrucciones": [q.texto() for q in b.instrucciones if q.op != "label"],
        "sucesores": [f"B{s + 1}" for s in b.sucesores],
        "salida": bool(b.instrucciones) and b.instrucciones[-1].op == "return",
    } for b in bloques]


def optimizar_programa(funciones: list[FuncionIR]) -> tuple[list[FuncionIR], list[dict]]:
    optimizadas: list[FuncionIR] = []
    registro: list[dict] = []
    for f in funciones:
        opt = Optimizador(f)
        instrucciones = opt.optimizar()
        optimizadas.append(FuncionIR(f.nombre, instrucciones, f.temporales, f.seguras, f.linea,
                                     f.parametros, f.variables))
        registro.extend(opt.registro)
    return optimizadas, registro
