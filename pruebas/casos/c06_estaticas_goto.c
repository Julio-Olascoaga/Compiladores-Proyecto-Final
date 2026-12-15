#include <stdio.h>
int llamadas_totales = 0;
int contador(void) { static int veces = 0; veces++; llamadas_totales++; return veces; }
int buscar(int m[3][4], int objetivo, int *fila, int *col) {
    int i, j;
    for (i = 0; i < 3; i++)
        for (j = 0; j < 4; j++)
            if (m[i][j] == objetivo) goto encontrado;
    return 0;
encontrado:
    *fila = i; *col = j;
    return 1;
}
int main(void) {
    int m[3][4] = {{1, 2, 3, 4}, {5, 6, 7, 8}, {9, 10, 11, 12}};
    int f = -1, c = -1, a, b;
    for (int k = 0; k < 4; k++) contador();
    a = contador();
    printf("veces=%d total=%d\n", a, llamadas_totales);
    b = buscar(m, 7, &f, &c);
    printf("encontrado=%d en (%d,%d)\n", b, f, c);
    printf("encontrado=%d\n", buscar(m, 70, &f, &c));
    a = (b = 3, b * 2);
    printf("coma: a=%d b=%d\n", a, b);
    printf("ternario: %s\n", a > 5 ? (b > 5 ? "ambos" : "solo a") : "ninguno");
    return 0;
}
