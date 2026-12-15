# Guía para la evaluación

Esta guía tiene dos partes: un guion para la **demostración funcional** y un banco de **preguntas de repaso** para la evaluación teórica individual. Cada respuesta indica dónde está el código correspondiente, para poder mostrarlo si se pide.

---

## Parte 1 · Guion de la demostración

### Antes de la evaluación

1. Comprobar que Python 3.10+ está instalado: `python --version`.
2. Ejecutar las pruebas una vez: `python -m unittest discover -s pruebas` (deben pasar las 48).
3. Iniciar con `python prisma.py` y dejar el navegador abierto. Si el navegador fallara, el modo terminal (`python prisma.py archivo.c --tokens --tac --optimizado`) muestra lo mismo.
4. Configurar `equipo.json` con los datos del equipo (aparecen en *Acerca del proyecto* y en el reporte).
5. En la computadora del proyector, revisar que se vea bien a 1280 × 720 o 1024 × 768 (la interfaz se adapta).

### Recorrido sugerido (10–12 minutos)

| Paso | Qué mostrar | Qué decir |
|---|---|---|
| 1 | Ejemplo *Registro de calificaciones*. Barra de fases. | «La herramienta recibe código C y lo pasa por las cinco fases; cada color es una fase.» |
| 2 | *Análisis léxico*: tabla de tokens, filtros por categoría, clic en un token. | Autómata finito, coincidencia más larga, tokens con línea y columna. |
| 3 | *Análisis sintáctico*: el árbol; contraer y expandir; clic en un nodo. | Descendente recursivo, un método por regla; el árbol ya muestra los tipos que agrega la fase semántica. |
| 4 | *Análisis semántico*: tabla de símbolos, ámbitos, *Estructuras en memoria* (ejemplo 04). | Cadena de ámbitos con tablas hash; desplazamientos y relleno por alineación. |
| 5 | *Código intermedio*: listado, cuádruplas y *Bloques básicos*. | Tres direcciones; código de saltos con cortocircuito; algoritmo de líderes. |
| 6 | Ejemplo *Optimización*: técnicas aplicadas, antes y después, registro de cambios. | Optimización local y global; expresiones disponibles y variables vivas. |
| 7 | *Resumen* → *Ejecución*: salida del programa y «misma salida ✓». | La máquina virtual demuestra que el código intermedio y el optimizado son correctos. |
| 8 | Ejemplos con errores (07 y 08). Clic en los diagnósticos. | Recuperación de errores: los reporta todos, en su línea, con sugerencia. |
| 9 | En vivo: borrar un `;` o escribir mal una variable. | El análisis se actualiza mientras se escribe. |

### Con el programa que proporcione el profesor

1. Pegarlo en el editor o usar *Abrir archivo* (también se puede arrastrar).
2. Si lee datos con `scanf`, escribirlos en *Entrada estándar* del Resumen y presionar *Ejecutar programa*.
3. Si tiene errores, empezar por el primero de la lista: suele provocar los siguientes.
4. Si usa un encabezado propio (`#include "archivo.h"`), la herramienta lo avisa; pegar su contenido arriba del programa permite analizarlo completo.
5. *Exportar reporte* deja constancia del análisis completo.

### Reparto sugerido entre los integrantes

Para que cada integrante domine una parte y todos puedan explicar el conjunto:

| Integrante | Fases | Archivos |
|---|---|---|
| A | Léxico y preprocesador | `lexico.py`, `preprocesador.py`, `tokens.py` |
| B | Sintáctico y AST | `sintactico.py`, `arbol.py`, `docs/GRAMATICA.md` |
| C | Semántico y tipos | `semantico.py`, `tipos.py`, `inicializadores.py` |
| D | Código intermedio, optimización y máquina virtual | `intermedio.py`, `optimizador.py`, `maquina.py` |
| Todos | Arquitectura, servidor e interfaz | `pipeline.py`, `servidor.py`, `web/` |

---

## Parte 2 · Preguntas de repaso

### Generales

**¿Cuáles son las fases de un compilador y cuáles implementa la herramienta?**
Análisis (léxico, sintáctico, semántico) y síntesis (código intermedio, optimización, código objeto). Prisma implementa las cinco primeras; en lugar de código objeto, ejecuta el código intermedio en una máquina virtual para validarlo. → `compilador/pipeline.py`.

**¿Qué es una pasada?** Un recorrido completo sobre la representación del programa. Prisma hace una pasada léxica, una de preprocesamiento, una sintáctica, una semántica sobre el AST, una de generación y varias de optimización hasta el punto fijo.

**¿Por qué no se usa gcc para analizar?** Las instrucciones lo prohíben y además los mensajes y estructuras internas (tokens, AST, tabla de símbolos, cuádruplas) deben ser propios para poder mostrarlos. gcc solo se usa en las pruebas, para comparar salidas.

**¿Cómo se comunican frontend y backend?** Por HTTP con JSON: `POST /api/analizar` envía el código y recibe el resultado de todas las fases. → `servidor.py`, `web/js/app.js`.

### Análisis léxico

**¿Qué es un token, un lexema y un patrón?** El token es la categoría (identificador, constante entera…); el lexema es el texto concreto (`contador`); el patrón es la regla que describe los lexemas de la categoría (letra seguida de letras, dígitos o guiones bajos).

**¿Cómo se implementó el analizador léxico?** Como un autómata finito determinista escrito a mano: el primer carácter elige el sub-autómata y cada método consume caracteres mientras la transición es válida. → `AnalizadorLexico.analizar`.

**¿Qué es la regla de la coincidencia más larga?** Ante varias lecturas posibles se elige el lexema más largo: `>>=` es un token. Se implementa probando los operadores ordenados de mayor a menor longitud. → `PUNTUACION` en `tokens.py`.

**¿Cómo distingue palabras reservadas de identificadores?** Lee un identificador y luego lo busca en una tabla hash de palabras reservadas.

**¿Qué errores léxicos detecta y cómo se recupera?** Caracteres no válidos, constantes mal formadas, cadenas, caracteres o comentarios sin cerrar, constante de carácter vacía. Modo pánico: registra el error, descarta lo dañado y continúa.

**¿Qué hace el preprocesador?** Incluye encabezados, expande macros (con conjuntos ocultos para evitar recursión infinita) y resuelve la compilación condicional. → `preprocesador.py`.

### Análisis sintáctico

**¿Qué tipo de analizador es?** Descendente recursivo predictivo (LL): construye el árbol de la raíz a las hojas, con un método por no terminal y sin retroceso.

**¿Qué condiciones debe cumplir la gramática?** No tener recursión por la izquierda y estar factorizada para decidir con pocos tokens de anticipación. La recursión por la izquierda de las expresiones (`E → E + T`) se reemplaza por un ciclo (`E → T { + T }`).

**¿Cómo maneja la precedencia y la asociatividad?** Un nivel de la gramática por nivel de precedencia (`NIVELES_BINARIOS`); el ciclo da asociatividad por la izquierda y la recursión en la asignación, por la derecha.

**¿Qué diferencia hay entre árbol de derivación y árbol de sintaxis abstracta?** El de derivación tiene un nodo por cada símbolo de la gramática aplicado; el AST conserva solo la estructura con significado (sin paréntesis, `;` ni no terminales intermedios). Prisma construye un AST.

**¿Qué es el problema del `else` ambiguo?** En `if (a) if (b) x; else y;` el `else` podría pertenecer a cualquiera de los dos `if`. C lo asocia con el más cercano; el analizador lo logra consumiendo el `else` en cuanto lo encuentra.

**¿Por qué C no es libre de contexto en la práctica?** Por los nombres de `typedef`: `T * x;` depende de si `T` es un tipo. El analizador consulta una tabla de nombres de tipo por ámbito.

**¿Cómo se recupera de errores sintácticos?** Inserción de `;` faltante (nivel de frase), modo pánico hasta un token de sincronización (`;`, `{`, `}` o inicio de sentencia) y supresión de errores en cascada. → `esperar_pyc`, `sincronizar`, `reportar`.

### Análisis semántico

**¿Qué es la tabla de símbolos y cómo está implementada?** La estructura que asocia cada nombre con su información (categoría, tipo, ámbito, tamaño, desplazamiento, usos). Es una cadena de ámbitos, cada uno con un diccionario y un apuntador al padre. → `Ambito`, `TablaSimbolos`.

**¿Cómo se resuelve el alcance de un nombre?** Se busca en el ámbito actual y se sube por la cadena hasta el global; el primero que lo contiene gana. Así una variable local oculta a una global del mismo nombre.

**¿Qué es la verificación de tipos?** Comprobar que cada operación reciba operandos de tipos permitidos y calcular el tipo del resultado, aplicando las conversiones aritméticas usuales. → `e_Binaria`, `conversion_aritmetica`.

**¿Qué es un lvalue?** Una expresión que designa un objeto en memoria y puede estar a la izquierda de `=`: variables, `a[i]`, `p->x`, `*p`. `5 = x` o `a + b = 3` son errores.

**¿Qué es un desplazamiento en la tabla de símbolos y por qué hay relleno en las estructuras?** La posición de la variable dentro de su registro de activación o segmento. Cada tipo se alinea a su tamaño (un `double` en múltiplos de 8), por eso el compilador inserta bytes de relleno. → `calcular_disposicion`.

**¿Qué es el plegado de constantes en esta fase?** Calcular en tiempo de compilación el valor de expresiones constantes; es necesario para validar tamaños de arreglo, etiquetas `case` y enumeraciones.

### Código intermedio

**¿Qué es el código de tres direcciones?** Una representación en la que cada instrucción tiene a lo sumo un operador y tres direcciones: dos operandos y un resultado (`t1 = b * c`).

**¿Qué son las cuádruplas, triples y triples indirectos?** Formas de almacenarlo. Cuádrupla: `(op, arg1, arg2, resultado)` con el resultado explícito. Triple: sin resultado; se hace referencia a la posición de la instrucción. Prisma usa cuádruplas porque permiten mover y eliminar instrucciones al optimizar sin renumerar referencias.

**¿Qué es un temporal?** Una variable generada por el compilador para guardar resultados intermedios (`t1`, `t2`…).

**¿Cómo se traducen `&&` y `||`?** Con código de saltos y evaluación en cortocircuito: si el lado izquierdo de `&&` es falso se salta sin evaluar el derecho. → `GeneradorCodigo.condicion`.

**¿Cómo se traduce el acceso `a[i]`?** Se calcula el desplazamiento `i * tamaño_del_elemento` y se usa una instrucción indexada: `t1 = i * 4; t2 = a[t1]`.

**¿Qué es la traducción dirigida por la sintaxis?** Asociar a cada construcción de la gramática un esquema de traducción; el generador recorre el AST y aplica el esquema de cada nodo.

### Optimización

**¿Qué es un bloque básico y cómo se obtiene?** Una secuencia de instrucciones sin saltos internos. Algoritmo de líderes: son líderes la primera instrucción, los destinos de salto y las instrucciones que siguen a un salto. → `construir_bloques`.

**¿Qué es el grafo de flujo de control?** El grafo cuyos nodos son los bloques básicos y cuyas aristas indican por dónde puede continuar la ejecución.

**Diferencia entre optimización local y global.** La local trabaja dentro de un bloque básico; la global considera todo el grafo de flujo y requiere análisis de flujo de datos.

**¿Qué es el análisis de variables vivas?** Determina en cada punto qué variables se usarán después antes de redefinirse. Es un análisis hacia atrás: `ent[B] = uso[B] ∪ (sal[B] − def[B])`, `sal[B] = ∪ ent[sucesores]`, iterado hasta el punto fijo. Una asignación a una variable muerta es código muerto.

**¿Qué es el análisis de expresiones disponibles?** Determina qué expresiones ya calculadas siguen siendo válidas en cada punto. Es hacia adelante y usa intersección en las uniones (la expresión debe estar disponible por *todos* los caminos). Permite eliminar subexpresiones comunes entre bloques.

**¿Por qué no se puede optimizar cualquier variable?** Por los alias: si se tomó su dirección (`&x`) o es global, puede cambiar a través de un puntero o en una llamada. Prisma solo optimiza agresivamente las variables seguras.

**¿Qué es la reducción de fuerza?** Reemplazar una operación costosa por una equivalente más barata: `x * 8` → `x << 3`.

**¿Cómo se comprueba que las optimizaciones son correctas?** Ejecutando el código original y el optimizado en la máquina virtual y comparando salidas, y comparando ambos con gcc en un corpus de 30 programas.

### Decisiones de diseño

**¿Por qué Python?** Legibilidad, cero dependencias (solo la biblioteca estándar) y velocidad suficiente: un programa típico se analiza en milisegundos.

**¿Por qué una interfaz web?** Permite visualizaciones ricas (árbol, grafos, tablas) con tecnologías estándar, se ejecuta en cualquier sistema operativo y no requiere instalar nada. Se sirve desde la misma computadora, sin Internet.

**¿Por qué escribir el analizador a mano y no usar yacc, Bison o ANTLR?** Para controlar los mensajes de error y la recuperación, resolver el caso de los typedef y poder explicar cada decisión del análisis.

**¿Qué limitaciones tiene?** Ver la sección 10 del manual técnico: no se admiten funciones al estilo K&R, `_Generic` ni encabezados locales, y la biblioteca estándar está resumida.
