/*
 * Programa sintácticamente correcto pero con errores semánticos:
 * la forma es válida, el significado no.
 */
#include <stdio.h>

struct Punto {
    int x;
    int y;
};

int cuadrado(int n) {
    if (n > 0)
        return n * n;                       /* puede terminar sin return    */
}

void saludar(void) {
    return 1;                               /* void no devuelve valor       */
}

int main(void) {
    int contador = 0;
    int contador = 5;                       /* redeclaración                */
    double promedio;
    char nombre[10];
    struct Punto p;
    int sin_usar;                           /* variable no utilizada        */

    total = contador + 1;                   /* identificador no declarado   */
    nombre = "Ana";                         /* asignación a un arreglo      */
    p.z = 4;                                /* miembro inexistente          */
    contador = 7.5;                         /* pérdida de la parte decimal  */
    printf("%d y %d\n", contador);          /* faltan argumentos            */
    scanf("%d", contador);                  /* falta el operador &          */
    scanf("%f", &promedio);                 /* double requiere %lf          */
    if (contador = 3) { }                   /* asignación como condición    */
    cuadrado(2, 3);                         /* demasiados argumentos        */
    imprimir(contador);                     /* función no declarada         */
    *contador = 2;                          /* desreferenciar un int        */
    contador % 2.5;                         /* % con un real                */
    break;                                  /* break fuera de un ciclo      */

    switch (contador) {
        case 1: break;
        case 1: break;                      /* case duplicado               */
    }
    return 0;
    contador++;                             /* código inalcanzable          */
}
