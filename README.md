# Prisma · Analizador de código C

**Proyecto final de Compiladores**

Prisma es una herramienta que recibe un programa escrito en lenguaje C, lo procesa con las cinco fases clásicas de un compilador y muestra, de forma clara y organizada, el resultado de cada una:

| Fase | Qué hace | Qué se muestra |
|---|---|---|
| 1. Análisis léxico | Escáner escrito a mano (autómata finito) y preprocesador (`#include`, `#define`, `#if`…) | Tabla de tokens con categoría, descripción, línea, columna y valor; identificadores; macros y encabezados |
| 2. Análisis sintáctico | Analizador descendente recursivo con recuperación de errores | Árbol de sintaxis abstracta (AST) interactivo y en esquema |
| 3. Análisis semántico | Tabla de símbolos con ámbitos, sistema de tipos y verificaciones de contexto | Tabla de símbolos, ámbitos, disposición de estructuras en memoria, funciones |
| 4. Código intermedio | Código de tres direcciones en cuádruplas | Listado, tabla de cuádruplas, bloques básicos y grafo de flujo |
| 5. Optimización | Optimizaciones locales y globales con análisis de variables vivas | Código antes y después, registro de cada transformación, grafo optimizado |

Además, Prisma **ejecuta** el código intermedio (original y optimizado) en una máquina virtual propia, con lo que demuestra que la traducción y las optimizaciones conservan el significado del programa.

Todos los errores y advertencias de todas las fases aparecen en un solo panel, enlazados con su línea en el editor y acompañados de una sugerencia de corrección.

![Árbol de sintaxis abstracta de un programa de ejemplo](docs/capturas/arbol-sintactico.png)

| | |
|---|---|
| ![Tabla de tokens](docs/capturas/tokens.png) | ![Errores semánticos con su línea y sugerencia](docs/capturas/errores-semanticos.png) |
| *Fase 1: tabla de tokens con filtros por categoría* | *Fase 3: tabla de símbolos y diagnósticos enlazados al código* |

![Optimización: técnicas aplicadas y código antes y después](docs/capturas/optimizacion.png)

---

## Requisitos

* **Python 3.10 o posterior.** No se necesita instalar ninguna biblioteca: el motor y el servidor usan solo la biblioteca estándar.
* Un navegador moderno (Chrome, Edge, Firefox o Safari).
* No requiere conexión a Internet: las fuentes tipográficas y todos los recursos de la interfaz se incluyen en el proyecto.

## Ejecución

Desde la carpeta del proyecto:

```bash
python prisma.py
```

En Windows también puede usarse `py prisma.py` o hacer doble clic en `iniciar.bat`; en macOS y Linux, `./iniciar.sh`.

El servidor inicia en `http://127.0.0.1:8765/` y abre el navegador automáticamente. Para detenerlo, presione `Ctrl + C` en la terminal.

Opciones:

```bash
python prisma.py --puerto 9000          # otro puerto
python prisma.py --sin-navegador        # no abrir el navegador
```

### Modo terminal (respaldo)

La herramienta también puede usarse sin interfaz gráfica:

```bash
python prisma.py programa.c                          # resumen y diagnósticos
python prisma.py programa.c --tokens --tac --optimizado
python prisma.py programa.c --entrada "5 3 8"        # datos para scanf
```

## Uso de la interfaz

1. **Cargue un programa**: escríbalo en el editor, ábralo con *Abrir archivo*, arrástrelo al editor o elija uno de los *Ejemplos*.
2. **Analice**: con *Análisis en vivo* activo, el programa se analiza mientras escribe. El botón *Analizar* (o `Ctrl + Enter`) ejecuta además el programa en la máquina virtual.
3. **Recorra las fases** con la barra superior (o `Alt + 1` … `Alt + 5`). Cada fase muestra su resultado y su estado: ✓ sin problemas, número de errores o advertencias, u *omitida* (la generación de código requiere un programa sin errores).
4. **Revise los diagnósticos**: haga clic en cualquiera para ir a su línea. Los errores se subrayan en el editor y se marcan en el margen.
5. **Ejecute** el programa desde el *Resumen*, escribiendo en *Entrada estándar* los datos que leería `scanf`.
6. **Exporte un reporte** completo (HTML listo para imprimir o guardar como PDF) con *Exportar reporte*.

Atajos: `Ctrl + Enter` analizar y ejecutar · `Ctrl + S` descargar el código · `Alt + 0…5` cambiar de fase · `Tab` / `Shift + Tab` sangrar.

## Estructura del proyecto

```
prisma/
├── prisma.py              Punto de entrada (interfaz gráfica o modo terminal)
├── servidor.py            Servidor HTTP y API REST (JSON)
├── equipo.json            Datos del equipo que aparecen en «Acerca del proyecto» y en el reporte
├── compilador/            Motor de análisis (backend)
│   ├── tokens.py          Vocabulario de C: categorías, palabras reservadas, operadores
│   ├── lexico.py          Fase 1: escáner (autómata finito escrito a mano)
│   ├── preprocesador.py   Directivas, expansión de macros, compilación condicional
│   ├── biblioteca.py      Encabezados resumidos de la biblioteca estándar
│   ├── arbol.py           Nodos del AST y su serialización
│   ├── tipos.py           Sistema de tipos de C (tamaños, alineación, conversiones)
│   ├── sintactico.py      Fase 2: analizador descendente recursivo
│   ├── semantico.py       Fase 3: tabla de símbolos y verificación de tipos
│   ├── inicializadores.py Inicializadores de arreglos y estructuras (elisión de llaves)
│   ├── intermedio.py      Fase 4: código de tres direcciones (cuádruplas)
│   ├── optimizador.py     Fase 5: bloques básicos, optimizaciones y variables vivas
│   ├── maquina.py         Máquina virtual que ejecuta el código intermedio
│   ├── diagnosticos.py    Estructura común de errores y advertencias
│   └── pipeline.py        Orquestación de las fases
├── web/                   Interfaz gráfica (frontend): HTML, CSS y JavaScript sin bibliotecas
├── ejemplos/              Programas de ejemplo (válidos y con errores intencionales)
├── pruebas/               Pruebas automatizadas y corpus de programas
└── docs/                  Manual técnico, gramática y guía para la evaluación
```

## Pruebas

```bash
python -m unittest discover -s pruebas -v      # 48 pruebas por fase, integración y robustez
python pruebas/diferencial.py                   # compara contra gcc (si está instalado)
```

La prueba diferencial compila cada programa del corpus con gcc, lo ejecuta y compara su salida con la del código intermedio original y optimizado de Prisma. Los 30 programas del corpus coinciden. Las pruebas de robustez alimentan al analizador con cientos de textos aleatorios y mutaciones de programas válidos para comprobar que nunca falla internamente.

## Documentación

* [`docs/MANUAL_TECNICO.md`](docs/MANUAL_TECNICO.md): arquitectura, algoritmos, estructuras de datos y decisiones de diseño de cada fase.
* [`docs/GRAMATICA.md`](docs/GRAMATICA.md): gramática del subconjunto de C reconocido, en notación EBNF, y su correspondencia con el código.
* [`docs/GUIA_DE_EVALUACION.md`](docs/GUIA_DE_EVALUACION.md): guion para la demostración y preguntas de repaso para la evaluación teórica.

## Alcance

Prisma reconoce C99/C11 de uso académico: tipos básicos y calificadores, punteros (incluidos punteros a función), arreglos multidimensionales, estructuras, uniones, enumeraciones, `typedef`, todas las sentencias de control (incluidos `switch`, `do-while` y `goto`), inicializadores designados, literales compuestos, arreglos de longitud variable y el preprocesador. Incluye declaraciones de `stdio.h`, `stdlib.h`, `string.h`, `math.h`, `ctype.h`, `stdbool.h`, `time.h`, `limits.h`, `stdint.h`, `conio.h` y otros encabezados comunes.

No se delega ninguna fase a un compilador externo: el análisis completo es propio.

## Créditos

Los datos del equipo se configuran en `equipo.json`.

Tipografías incluidas: Latin Modern Roman (GUST Font License), Fira Sans (SIL Open Font License) y DejaVu Sans Mono (licencia libre de Bitstream Vera/DejaVu). Sus licencias están en `web/fuentes/licencias/`.
