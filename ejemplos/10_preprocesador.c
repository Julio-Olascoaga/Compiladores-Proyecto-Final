/*
 * Preprocesador: macros de objeto y de función, operadores # y ##,
 * compilación condicional y encabezados de la biblioteca estándar.
 */
#include <stdio.h>
#include <math.h>
#include <stdbool.h>

#define VERSION 2
#define PI_APROX 3.14159
#define CUADRADO(x) ((x) * (x))
#define MAXIMO(a, b) ((a) > (b) ? (a) : (b))
#define MOSTRAR(expr) printf(#expr " = %d\n", (expr))
#define CAMPO(n) valor_##n

#if VERSION >= 2
#define MENSAJE "Version moderna"
#else
#define MENSAJE "Version anterior"
#endif

#ifdef DEPURACION
#error "Este bloque se excluye porque DEPURACION no esta definida"
#endif

int main(void) {
    int CAMPO(1) = 7, CAMPO(2) = 12;
    bool listo = true;
    double radio = 2.0;

    printf("%s\n", MENSAJE);
    MOSTRAR(CUADRADO(valor_1 + 1));
    MOSTRAR(MAXIMO(valor_1, valor_2));
    printf("Area del circulo: %.3f\n", PI_APROX * CUADRADO(radio));
    printf("Raiz de 2: %.5f\n", sqrt(2.0));
    if (listo)
        printf("Listo\n");
    return 0;
}
