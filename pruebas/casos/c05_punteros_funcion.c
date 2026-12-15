#include <stdio.h>
int sumar(int a, int b) { return a + b; }
int restar(int a, int b) { return a - b; }
int multiplicar(int a, int b) { return a * b; }
int aplicar(int (*f)(int, int), int a, int b) { return f(a, b); }
void para_cada(int *v, int n, void (*accion)(int *)) { for (int i = 0; i < n; i++) accion(&v[i]); }
void duplicar(int *x) { *x *= 2; }
int main(void) {
    int (*operaciones[3])(int, int) = {sumar, restar, multiplicar};
    const char *nombres[] = {"suma", "resta", "producto"};
    int v[5] = {1, 2, 3, 4, 5};
    int (*op)(int, int) = &restar;
    for (int i = 0; i < 3; i++)
        printf("%s(12, 4) = %d\n", nombres[i], operaciones[i](12, 4));
    printf("aplicar: %d %d\n", aplicar(multiplicar, 6, 7), (*op)(10, 3));
    para_cada(v, 5, duplicar);
    for (int i = 0; i < 5; i++) printf("%d ", v[i]);
    printf("\n");
    return 0;
}
