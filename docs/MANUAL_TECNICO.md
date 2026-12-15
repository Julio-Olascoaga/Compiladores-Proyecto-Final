# Manual técnico de Prisma

Este documento describe la arquitectura de la herramienta, los algoritmos y estructuras de datos de cada fase y las decisiones de diseño que se tomaron. Cada sección indica el archivo y las funciones donde está implementado lo que se describe.

---

## 1. Arquitectura general

Prisma se divide en dos partes que se comunican con JSON por HTTP:

```
 ┌────────────────────── Frontend (web/) ──────────────────────┐
 │  Editor con resaltado · barra de fases · paneles · reportes  │
 │  HTML + CSS + JavaScript sin bibliotecas, funciona sin red   │
 └──────────────┬───────────────────────────────▲──────────────┘
                │ POST /api/analizar             │ JSON con el resultado
                │ {codigo, entrada, ejecutar}    │ de todas las fases
 ┌──────────────▼────────── Backend ─────────────┴──────────────┐
 │  servidor.py   http.server (biblioteca estándar)             │
 │  compilador/pipeline.py  orquesta las fases:                 │
 │                                                              │
 │  texto ─► léxico ─► preprocesador ─► sintáctico ─► AST       │
 │                                                    │         │
 │           tabla de símbolos ◄── semántico ◄────────┘         │
 │                                    │ AST anotado con tipos   │
 │                                    ▼                         │
 │        código intermedio (cuádruplas) ─► optimizador         │
 │                    │                         │               │
 │                    └──► máquina virtual ◄────┘ (verificación)│
 └──────────────────────────────────────────────────────────────┘
```

**Por qué esta arquitectura.** El motor es una biblioteca de Python independiente de la interfaz: `pipeline.analizar(texto)` devuelve un diccionario con todo el resultado. Eso permite usarlo desde la interfaz web, desde la terminal (`prisma.py archivo.c`) y desde las pruebas automatizadas sin duplicar código. El servidor usa solo la biblioteca estándar, de modo que el día de la evaluación basta con tener Python instalado.

### Estructuras de datos compartidas

| Estructura | Archivo | Contenido |
|---|---|---|
| `Token` | `tokens.py` | categoría, lexema, línea, columna, valor, sufijo, conjunto oculto de macros |
| `Diagnostico` | `diagnosticos.py` | fase, severidad (error/advertencia/nota), mensaje, línea, columna, sugerencia |
| `Nodo` | `arbol.py` | clase (`If`, `Binaria`…), posición, campos con nombre, tipo y valor constante anotados |
| `Tipo` y subclases | `tipos.py` | `TipoBasico`, `TipoPuntero`, `TipoArreglo`, `TipoFuncion`, `TipoStruct`, `TipoEnum` |
| `Simbolo`, `Ambito` | `semantico.py` | entrada de la tabla de símbolos y ámbito léxico |
| `Cuadrupla` | `intermedio.py` | operador, argumento 1, argumento 2, resultado (+ línea y tipo) |

Todas las fases escriben en un mismo `ColectorDiagnosticos`, lo que permite mostrar todos los problemas juntos y ordenados por línea.

---

## 2. Fase 1 · Análisis léxico (`lexico.py`)

### Algoritmo

El escáner es la implementación directa de un **autómata finito determinista** escrito a mano. El método `analizar` es el estado inicial: lee el carácter actual y, según su clase, entra a un sub-autómata:

| Primer carácter | Sub-autómata | Método |
|---|---|---|
| letra o `_` | identificador / palabra reservada | `identificador` |
| dígito, o `.` seguido de dígito | constante numérica | `numero` |
| `"` | cadena | `cadena` |
| `'` | constante de carácter | `caracter` |
| `/` seguido de `/` o `*` | comentario | `comentario_de_linea`, `comentario_de_bloque` |
| `#` al inicio de línea | directiva | `directiva` |
| otro | operador o delimitador | `puntuacion` |

Cada sub-autómata consume caracteres mientras la transición sea válida y emite un token con su posición. Las palabras reservadas se reconocen como identificadores y después se buscan en una tabla hash (`PALABRAS_RESERVADAS`), técnica más simple y eficiente que codificar un estado por cada palabra.

**Coincidencia más larga (maximal munch).** Los signos de puntuación se prueban del más largo al más corto (`PUNTUACION` está ordenada por longitud), así `>>=` es un token y no `>`, `>`, `=`; y `a+++b` se lee `a`, `++`, `+`, `b`, igual que en un compilador real.

**Números.** Primero se lee un «número de preprocesamiento» completo (dígitos, letras, puntos y signos después de `e`) y luego se valida con expresiones regulares (`RE_ENTERO`, `RE_REAL`). Así `12abc` o `3.14.15` se reportan como una sola constante mal formada, con un mensaje específico (octal con 8 o 9, hexadecimal sin dígitos, dos puntos decimales, exponente vacío…).

### Errores léxicos y recuperación

Errores detectados: carácter no reconocido (`@`, `$`, `` ` ``), constante mal formada, cadena o carácter sin cerrar, comentario sin cerrar, constante de carácter vacía, secuencia de escape desconocida (advertencia) e identificadores con caracteres fuera del juego básico (`año`). La recuperación es en **modo pánico**: se registra el error, se descarta el carácter o el lexema dañado y el escáner continúa, de modo que un error no impide encontrar los siguientes.

### Preprocesador (`preprocesador.py`)

Recibe los tokens y procesa las directivas:

* **`#include <…>`** inserta en el flujo los tokens de un encabezado resumido de la biblioteca estándar (`biblioteca.py`). Es exactamente lo que hace un compilador real (inclusión textual), por lo que los prototipos de `printf`, `malloc`, etc. pasan por las fases sintáctica y semántica como el resto del programa. Un encabezado repetido se ignora (equivale a una guarda de inclusión).
* **`#define`** registra macros de objeto y de función (con parámetros variables `...` y `__VA_ARGS__`).
* **Expansión de macros con conjuntos ocultos** (algoritmo de Prosser): cada token guarda el conjunto de macros que lo produjeron; una macro nunca se re-expande dentro de su propia expansión, lo que evita la recursión infinita en `#define X X + 1`. Se implementan `#` (convertir a cadena) y `##` (pegar tokens).
* **Compilación condicional** con una pila: `#if`, `#ifdef`, `#ifndef`, `#elif`, `#else`, `#endif`. La condición de `#if` se evalúa con un intérprete seguro de expresiones enteras (`_evaluar_constante_python` recorre el árbol de `ast` y solo admite números y operadores; nunca usa `eval`).

---

## 3. Fase 2 · Análisis sintáctico (`sintactico.py`)

### Algoritmo: descendente recursivo

Cada regla de la gramática (ver `GRAMATICA.md`) es un método. Por ejemplo, la regla

```ebnf
sentencia_while = "while" "(" expresion ")" sentencia ;
```

se implementa como:

```python
def sentencia_while(self):
    palabra = self.consumir()                       # "while"
    cond = self._condicion_entre_parentesis(palabra) # "(" expresion ")"
    cuerpo = self.sentencia()                        # sentencia
    return self.nodo("While", palabra, condicion=cond, cuerpo=cuerpo)
```

El analizador es **predictivo**: decide qué regla aplicar mirando el token actual y, cuando hace falta, uno más (`self.ver()`), sin retroceso. Esto lo hace lineal en el número de tokens.

**Expresiones.** Hay un nivel por precedencia (`NIVELES_BINARIOS`, de `||` hasta `* / %`). El método `binaria(nivel)` analiza el nivel siguiente y luego, mientras encuentre un operador de su nivel, construye un nodo `Binaria`. El ciclo produce asociatividad por la izquierda (`a - b - c` = `(a - b) - c`) sin recursión por la izquierda, que haría ciclar a un analizador descendente. La asignación y el operador `? :` se asocian por la derecha mediante recursión.

**Problemas propios de C resueltos:**

1. *Nombres de typedef.* `T * x;` es declaración si `T` es un tipo y expresión si no. El analizador mantiene una pila de ámbitos con los nombres declarados con `typedef` (`ambitos_nombres`), y una variable que oculta un typedef en un ámbito interior también se registra.
2. *Declaradores.* Para `int (*f)(int)` los sufijos (arreglo, función) se aplican antes que los punteros, salvo que haya paréntesis. `_declarador` devuelve una **función de transformación** que, aplicada al tipo base, construye el tipo completo en el orden correcto.
3. *Conversión frente a paréntesis.* `(T) x` es una conversión solo si después de `(` viene un nombre de tipo.
4. *`else` ambiguo.* Se asocia con el `if` más cercano.

### El AST (`arbol.py`)

Se usa una clase de nodo genérica con campos con nombre (`If(condicion, entonces, sino)`). Todas las fases lo recorren con el patrón **visitante** (un método `s_If`, `e_Binaria`… por clase de nodo) y la serialización a JSON para la interfaz es genérica: cada campo que contiene un nodo se convierte en una arista con nombre (*condición*, *cuerpo*…). El AST omite los detalles sintácticos que no aportan significado (paréntesis, punto y coma).

### Recuperación de errores

Se combinan tres técnicas:

* **Nivel de frase (inserción de token).** Si falta `;` y la siguiente construcción empieza en otra línea, se informa «Falta «;»» en la línea correcta y se continúa como si estuviera (`esperar_pyc`). Es el error más frecuente y así no genera errores en cascada.
* **Modo pánico.** Ante cualquier otro error, se descartan tokens hasta un punto de sincronización: `;`, `{`, `}` o una palabra que inicia sentencia en otra línea (`sincronizar`). Fuera de funciones se salta un bloque `{ … }` completo (`sincronizar_global`).
* **Supresión de cascadas.** Se reporta como máximo un error sintáctico por línea y ninguno en una línea que ya tiene un error léxico; además se limita el total a 60.

Los mensajes son específicos: «Falta «)» para cerrar el «(» de la línea 18», ««else» sin un «if» correspondiente», «Se encontró … fuera de una función» y sugerencias como «¿Quiso escribir la palabra reservada «return»?» (distancia de edición con `difflib`).

---

## 4. Fase 3 · Análisis semántico (`semantico.py`, `tipos.py`)

### Tabla de símbolos

Es una **cadena de ámbitos**: cada `Ambito` tiene un diccionario (tabla hash) nombre → `Simbolo` y un apuntador a su ámbito padre. Se abre un ámbito por función, por bloque `{ }` y por la cabecera de cada `for`. La búsqueda (`Ambito.buscar`) recorre la cadena del ámbito actual al global: O(profundidad de anidamiento) con búsqueda O(1) en cada nivel. Esto implementa el alcance léxico de C, incluido el ocultamiento de una variable externa por otra interna del mismo nombre.

Cada símbolo guarda: nombre, categoría (variable, parámetro, función, typedef, estructura, constante de enumeración), tipo, ámbito, línea, líneas donde se usa, si está inicializado, si se tomó su dirección, tamaño y **desplazamiento** (posición en el registro de activación o en el segmento de datos, alineada según el tipo, modelo LP64).

### Sistema de tipos

Los tipos son árboles de objetos (`TipoPuntero(TipoArreglo(INT, 10))`). Se implementan:

* tamaño (`tamano_de`) y alineación, y la **disposición de estructuras** con relleno (`calcular_disposicion`);
* **conversiones aritméticas usuales** de C11 §6.3.1.8 (`conversion_aritmetica`) y promoción de enteros;
* **decadencia** de arreglos y funciones a punteros (`decaer`);
* **compatibilidad** de tipos (`compatibles`) y la noción de *lvalue modificable*.

Cada expresión queda anotada con su tipo (`nodo.tipo`). Cuando es constante también se anota su valor (`nodo.valor_constante`), calculado con la aritmética de C (división truncada hacia cero, desbordamiento modular de 32 bits): así se evalúan tamaños de arreglo, etiquetas `case` y enumeraciones.

### Verificaciones

| Tipo | Ejemplos |
|---|---|
| Declaraciones | no declarado (con sugerencia «¿Quiso decir…?» o el `#include` que falta), redeclaración en el mismo ámbito, tipos en conflicto entre prototipo y definición, variable `void`, tipo incompleto, arreglo sin tamaño |
| Tipos | operandos inválidos, `%` con reales, asignación a arreglo (sugiere `strcpy`), modificar `const`, asignar a algo que no es lvalue, punteros incompatibles, pérdida de decimales, desreferenciar algo que no es puntero, `.` frente a `->`, miembro inexistente |
| Funciones | número de argumentos, tipos de los argumentos, `return` con valor en función `void`, función que puede terminar sin `return` (análisis de flujo `siempre_retorna`), uso antes de declarar |
| Contexto | `break`/`continue` fuera de ciclo, `case` fuera de `switch`, `case` duplicado o no constante, `default` repetido, `goto` a etiqueta inexistente, código inalcanzable |
| Calidad | variable sin usar o asignada sin usar, posible uso sin inicializar, asignación como condición (`if (x = 3)`), comparación sin efecto (`x == 4;`), índice constante fuera de rango, división entre cero, `sizeof` de un parámetro arreglo |
| Biblioteca | formatos de `printf`/`scanf` contra sus argumentos (`%d` con `double`, `scanf` sin `&`, `%f` en lugar de `%lf`), `gets` inseguro |

---

## 5. Fase 4 · Código intermedio (`intermedio.py`)

### Representación

Código de **tres direcciones** almacenado como **cuádruplas** `(op, arg1, arg2, resultado)`, con la notación de Aho, Lam, Sethi y Ullman:

| Forma | Cuádrupla |
|---|---|
| `x = y op z` | `(op, y, z, x)` |
| `x = op y` | `(menos | ! | ~, y, –, x)` |
| `x = (tipo) y` | `(cast, y, tipo, x)` |
| `x = y[i]` · `x[i] = y` | `([], y, i, x)` · `([]=, i, y, x)` |
| `x = &y` · `x = *y` · `*x = y` | `(dir, y, –, x)` · `(deref, y, –, x)` · `(deref=, y, –, x)` |
| `goto L` · `if x relop y goto L` | `(goto, –, –, L)` · `(if, x, y, L)` con `rel` |
| `param x` · `x = call f, n` · `return x` | `(param, x)` · `(call, f, n, x)` · `(return, x)` |

### Traducción dirigida por la sintaxis

El generador recorre el AST anotado. Los esquemas de traducción de las sentencias de control son:

```
if (C) S1 else S2          while (C) S              for (I; C; P) S
    saltos(C, -, Lf)       Li: saltos(C, -, Lfin)       I
    S1                         S                    Lp: saltos(C, -, Lfin)
    goto Lfin                  goto Li                  S
Lf: S2                     Lfin:                    Lc: P          (continue → Lc)
Lfin:                                                   goto Lp
                                                    Lfin:          (break → Lfin)
```

**Código de saltos para condiciones** (`condicion(e, verdadero, falso)`): las expresiones booleanas no se calculan como valores sino como saltos, con **evaluación en cortocircuito** de `&&` y `||`, y la técnica de **caída** (*fall-through*): cuando el destino verdadero es la instrucción siguiente se pasa `None` y se emite un solo `ifFalse`. Ejemplo real:

```c
while (i < n && v[i] >= 0) {               L1:
    if (v[i] % 2 == 0)                         ifFalse i < n goto L2
        s = s + v[i];                          t1 = i * 4
    i++;                                       t2 = v + t1
}                                              t3 = *t2
                                               ifFalse t3 >= 0 goto L2
                                               …
                                               goto L1
                                           L2:
```

**Arreglos y estructuras.** Los accesos se traducen a desplazamientos en bytes con el tamaño del elemento: `a[i]` con `int a[10]` produce `t = i * 4; x = a[t]`; para arreglos multidimensionales los desplazamientos se suman; un miembro `p.y` es `p[8]` si `y` está en el desplazamiento 8. Internamente se usan *descriptores de lvalue* (`Var`, `Indexado`, `Deref`) para generar lecturas, escrituras y direcciones sin duplicar lógica.

**Conversiones explícitas.** Las conversiones implícitas que decidió el análisis semántico se hacen explícitas: `t = (double) i` al mezclar enteros y reales, o `c = (char) t` al estrechar.

**Temporales.** Se crean con `temp()` (`t1`, `t2`…). Cuando el resultado de una operación se asigna directamente a una variable, el generador escribe en ella y evita el temporal (`x = a + b` en vez de `t1 = a + b; x = t1`).

---

## 6. Fase 5 · Optimización (`optimizador.py`)

### Bloques básicos y grafo de flujo

`construir_bloques` aplica el **algoritmo de los líderes**: es líder la primera instrucción, todo destino de salto (etiqueta) y toda instrucción que sigue a un salto o `return`. Cada bloque va de un líder al siguiente. Las aristas del grafo de flujo son la caída a la instrucción siguiente y los destinos de los saltos.

### Optimizaciones locales (dentro de cada bloque)

`optimizar_bloque` recorre el bloque manteniendo tres tablas de hechos: constantes conocidas (`x = 5`), copias (`x = y`) y expresiones disponibles (`a + b` está en `t1`). Para cada instrucción:

1. **Propagación de constantes y de copias**: sustituye los operandos por su constante o su original.
2. **Plegado de constantes**: `t = 4 * 2` → `t = 8` (aritmética de C con desbordamiento).
3. **Simplificación algebraica**: `x + 0`, `x * 1`, `x - x`, `x * 0` (solo enteros).
4. **Reducción de fuerza**: `x * 2` → `x + x`; `x * 2^k` → `x << k`.
5. **Subexpresiones comunes**: si `a + b` ya está en `t1`, `t2 = a + b` → `t2 = t1`.
6. Actualiza los hechos: una asignación a `x` invalida todo lo que dependa de `x`.

### Optimizaciones globales

* **Subexpresiones comunes globales** con el análisis de **expresiones disponibles** (flujo de datos hacia adelante; en los puntos de unión se usa la intersección):

  ```
  ent[B] = ∩ sal[P]  para todo predecesor P        sal[B] = gen[B] ∪ (ent[B] − kill[B])
  ```

  Los hechos son pares (expresión, variable que contiene su valor), así una expresión recalculada en otro bloque se reemplaza por una copia de esa variable. En el ejemplo de la sección anterior, `t4 = i * 4` y `t8 = i * 4` se sustituyen por `t1`.
* **Plegado de saltos**: `if 1 goto L` → `goto L`; `ifFalse 1 goto L` se elimina.
* **Código inalcanzable**: recorrido en profundidad desde el bloque de entrada; los bloques no alcanzados se eliminan (por ejemplo, el cuerpo de `if (DEPURAR)` con `DEPURAR` = 0).
* **Optimización de saltos**: salto a salto (`goto L1` con `L1: goto L2` → `goto L2`), salto a la instrucción siguiente, e inversión de `if c goto L1; goto L2; L1:` en `ifFalse c goto L2`.
* **Código muerto** con el análisis de **variables vivas** (flujo de datos hacia atrás; unión en los puntos de bifurcación):

  ```
  sal[B] = ∪ ent[S]  para todo sucesor S          ent[B] = uso[B] ∪ (sal[B] − def[B])
  ```

  Una asignación a una variable que no está viva después de ella se elimina; si es una llamada, se conserva la llamada (por sus efectos) y se descarta su resultado.

Las pasadas se repiten hasta alcanzar un **punto fijo** (ninguna produce cambios), porque cada una crea oportunidades para las demás: plegar una constante puede volver constante un salto, lo que hace inalcanzable un bloque, lo que vuelve muertas otras asignaciones.

### Corrección: el problema de los alias

Una variable cuya dirección se toma (`&x`) puede modificarse a través de un puntero, y una global puede modificarse en cualquier llamada. Por eso las optimizaciones solo eliminan o reescriben asignaciones a **variables seguras** (temporales y locales escalares cuya dirección nunca se toma), y las llamadas y escrituras `*p = …` invalidan los hechos sobre las demás. El conjunto de variables seguras lo calcula el generador a partir de la tabla de símbolos (`FuncionIR.seguras`).

---

## 7. Máquina virtual y verificación (`maquina.py`)

La máquina virtual ejecuta las cuádruplas con:

* una **memoria direccionable por bytes** (diccionario dirección → valor) en la que cada variable tiene una dirección; los arreglos y estructuras ocupan bloques contiguos;
* una **pila explícita de registros de activación** (no usa la recursión de Python, así un programa recursivo profundo no la desborda);
* aritmética de C según el tipo de cada cuádrupla (división entera truncada, desbordamiento modular, conversiones);
* una biblioteca simulada: `printf`/`scanf` y su familia, cadenas, memoria dinámica, `qsort` con función de comparación del programa, matemáticas y `ctype`;
* un límite de instrucciones para detectar ciclos infinitos.

**Prueba diferencial** (`pruebas/diferencial.py`): cada programa del corpus se compila con gcc y se ejecuta; su salida se compara con la del código intermedio original y la del optimizado. Los 30 programas coinciden. Esta es la evidencia de que la generación de código y las optimizaciones conservan el significado de los programas. La interfaz muestra además las instrucciones ejecutadas antes y después de optimizar.

---

## 8. Interfaz gráfica (`web/`)

* **Sin frameworks ni CDN**: HTML, CSS y JavaScript estándar; las tipografías están en `web/fuentes/`. Funciona sin Internet.
* **Editor** (`editor.js`): un `<textarea>` transparente sobre un `<pre>` resaltado. Marca errores con subrayado ondulado y puntos en el margen, sangría automática, arrastrar y soltar archivos.
* **Análisis en vivo**: cada cambio del editor dispara un análisis tras 650 ms de inactividad; las respuestas viejas se descartan con un número de solicitud.
* **Visualizaciones propias en SVG**: árbol sintáctico con distribución por ancho de subárbol, contraer/expandir, desplazamiento y acercamiento (`arbol.js`); grafo de flujo con caídas verticales, saltos hacia adelante a la derecha y ciclos a la izquierda (`grafo.js`); disposición de estructuras en memoria.
* **Reporte** (`reporte.js`): documento HTML autónomo con todas las fases, listo para imprimir o guardar como PDF.
* **Identidad visual**: cada fase tiene un color del espectro (violeta → bermellón) que la identifica en la barra superior, los títulos y los diagnósticos.

### API

`POST /api/analizar` con `{"codigo": "...", "entrada": "...", "ejecutar": true}` devuelve:

```json
{
  "ok": true,
  "resumen": {"errores": 0, "advertencias": 1, "lineas": 45, "tiempo_ms": 13.3},
  "fases": [{"clave": "lexico", "estado": "ok", "metrica": "310 tokens", "tiempo_ms": 4.5}, …],
  "diagnosticos": [{"fase": "semántica", "severidad": "advertencia", "mensaje": "…",
                    "linea": 12, "columna": 5, "sugerencia": "…"}],
  "lexico": {"tokens": […], "conteo": {…}, "identificadores": […], "macros": […]},
  "sintactico": {"arbol": {…}, "nodos": 189, "profundidad": 11},
  "semantico": {"simbolos": […], "ambitos": […], "estructuras": […], "funciones": […]},
  "intermedio": {"disponible": true, "funciones": [{"instrucciones": […], "bloques": […]}]},
  "optimizacion": {"antes": 94, "despues": 90, "registro": […], "por_tecnica": {…}},
  "ejecucion": {"original": {"salida": "…", "pasos": 278}, "optimizado": {…}, "coinciden": true}
}
```

---

## 9. Robustez

* Cada fase se ejecuta aislada (`pipeline.fase`): una excepción interna se convierte en diagnóstico y la herramienta sigue respondiendo.
* Las fases posteriores se ejecutan aun con errores en las anteriores cuando tiene sentido (el análisis semántico corre sobre el AST recuperado); la generación de código se omite si hay errores, como en un compilador real.
* Límite de tamaño de entrada, de errores, de expansiones de macros y de instrucciones ejecutadas; límite de recursión ampliado y pila de hilos de 64 MB para expresiones muy anidadas.
* Pruebas: 48 pruebas unitarias y de integración, 370 entradas aleatorias o mutadas en cada ejecución, y 400 archivos C reales del sistema analizados sin ningún fallo interno.

## 10. Decisiones y limitaciones conocidas

* **Python** se eligió por legibilidad (el código se puede explicar línea por línea) y porque no requiere instalación adicional. El rendimiento es más que suficiente: un programa típico se analiza en 5–20 ms.
* **Analizador escrito a mano en lugar de un generador (yacc/ANTLR)**: permite mensajes de error precisos, recuperación fina y resolver los casos sensibles al contexto de C (nombres de typedef).
* **Modelo de datos LP64** para tamaños y desplazamientos (el de Linux y macOS de 64 bits).
* No se implementan: definiciones de función al estilo K&R, `_Generic`, campos de bits en la máquina virtual, aritmética compleja ni encabezados locales (`#include "archivo.h"` se reporta como no disponible). La biblioteca estándar está resumida a las funciones de uso académico más frecuente.
* La máquina virtual sigue un orden de evaluación de argumentos de izquierda a derecha; C deja ese orden sin especificar, así que un programa cuyo resultado depende de él puede diferir de gcc (que evalúa de derecha a izquierda).
