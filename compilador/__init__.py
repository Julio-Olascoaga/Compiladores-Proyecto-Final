"""
Prisma · Analizador de código C.

Paquete con las fases del compilador:

    lexico         Fase 1: análisis léxico (escáner, autómata finito)
    preprocesador  Directivas #include, #define, #if…
    sintactico     Fase 2: análisis sintáctico descendente recursivo → AST
    semantico      Fase 3: tabla de símbolos, tipos y verificaciones
    intermedio     Fase 4: código de tres direcciones (cuádruplas)
    optimizador    Fase 5: optimización local y global
    pipeline       Orquestación de todas las fases
"""
__version__ = "1.0.0"
