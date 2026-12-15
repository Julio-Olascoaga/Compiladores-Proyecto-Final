/*
 * Arreglos y matrices: ordenamiento burbuja, búsqueda binaria
 * y multiplicación de matrices.
 */
#include <stdio.h>

#define N 10
#define FILAS 3
#define COLUMNAS 3

void intercambiar(int *a, int *b) {
    int temporal = *a;
    *a = *b;
    *b = temporal;
}

void burbuja(int v[], int n) {
    int hubo_cambio;
    do {
        hubo_cambio = 0;
        for (int i = 0; i < n - 1; i++) {
            if (v[i] > v[i + 1]) {
                intercambiar(&v[i], &v[i + 1]);
                hubo_cambio = 1;
            }
        }
        n--;
    } while (hubo_cambio);
}

int busqueda_binaria(const int v[], int n, int clave) {
    int bajo = 0, alto = n - 1;
    while (bajo <= alto) {
        int medio = (bajo + alto) / 2;
        if (v[medio] == clave)
            return medio;
        if (v[medio] < clave)
            bajo = medio + 1;
        else
            alto = medio - 1;
    }
    return -1;
}

void multiplicar(int a[FILAS][COLUMNAS], int b[FILAS][COLUMNAS], int c[FILAS][COLUMNAS]) {
    for (int i = 0; i < FILAS; i++)
        for (int j = 0; j < COLUMNAS; j++) {
            c[i][j] = 0;
            for (int k = 0; k < COLUMNAS; k++)
                c[i][j] += a[i][k] * b[k][j];
        }
}

int main(void) {
    int datos[N] = {42, 7, 19, 73, 4, 88, 23, 56, 15, 31};
    int a[FILAS][COLUMNAS] = {{1, 2, 3}, {4, 5, 6}, {7, 8, 9}};
    int identidad[FILAS][COLUMNAS] = {{2, 0, 0}, {0, 2, 0}, {0, 0, 2}};
    int resultado[FILAS][COLUMNAS];

    burbuja(datos, N);
    printf("Ordenado:");
    for (int i = 0; i < N; i++)
        printf(" %d", datos[i]);
    printf("\n");

    printf("Posicion de 56: %d\n", busqueda_binaria(datos, N, 56));
    printf("Posicion de 50: %d\n", busqueda_binaria(datos, N, 50));

    multiplicar(a, identidad, resultado);
    for (int i = 0; i < FILAS; i++) {
        for (int j = 0; j < COLUMNAS; j++)
            printf("%4d", resultado[i][j]);
        printf("\n");
    }
    return 0;
}
