/*
 * Programa diseñado para mostrar las optimizaciones del código intermedio:
 * plegado y propagación de constantes, subexpresiones comunes, reducción de
 * fuerza, simplificación algebraica, código muerto y código inalcanzable.
 */
#include <stdio.h>

#define DEPURAR 0
#define ANCHO 8
#define ALTO 4

int area_rectangulo(int base, int altura) {
    int escala = 1;
    int area = base * altura * escala;     /* x * 1 -> x                 */
    int sin_uso = base + 99;                /* código muerto              */
    return area + 0;                        /* x + 0 -> x                 */
}

int distancia(int x1, int y1, int x2, int y2) {
    int dx = (x2 - x1) * (x2 - x1);         /* subexpresión común         */
    int dy = (y2 - y1) * (y2 - y1);
    return dx + dy;
}

int main(void) {
    int celdas = ANCHO * ALTO;              /* plegado: 8 * 4 -> 32       */
    int mitad = celdas / 2;                 /* propagación: 32 / 2 -> 16  */
    int suma = 0;

    for (int i = 0; i < celdas; i++) {
        suma += i * 4;                      /* reducción de fuerza: << 2  */
        if (DEPURAR) {                      /* condición siempre falsa    */
            printf("i = %d\n", i);
        }
    }

    while (0) {                             /* ciclo inalcanzable         */
        suma = -1;
    }

    printf("celdas=%d mitad=%d suma=%d\n", celdas, mitad, suma);
    printf("area=%d distancia2=%d\n", area_rectangulo(ANCHO, ALTO), distancia(1, 2, 4, 6));
    return 0;
}
