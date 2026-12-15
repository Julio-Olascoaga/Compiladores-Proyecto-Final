#include <stdio.h>
void intercambiar(int **a, int **b) { int *t = *a; *a = *b; *b = t; }
int suma_arreglo(int *inicio, int *fin) { int s = 0; while (inicio < fin) s += *inicio++; return s; }
void llenar(int *v, int n, int valor) { int *p; for (p = v; p != v + n; ++p) *p = valor++; }
int main(void) {
    int x = 10, y = 20;
    int *px = &x, *py = &y;
    int **ppx = &px;
    int datos[8];
    int *pares[3];
    intercambiar(&px, &py);
    printf("%d %d %d\n", *px, *py, **ppx);
    **ppx = 99;
    printf("x=%d y=%d\n", x, y);
    llenar(datos, 8, 3);
    printf("suma=%d dif=%ld\n", suma_arreglo(datos, datos + 8), (long)(&datos[7] - &datos[2]));
    pares[0] = &datos[0]; pares[1] = &datos[4]; pares[2] = datos + 7;
    for (int i = 0; i < 3; i++) printf("pares[%d] -> %d\n", i, *pares[i]);
    *(datos + 2) = *(datos + 1) * 2;
    printf("%d %d\n", datos[2], 3[datos]);
    return 0;
}
