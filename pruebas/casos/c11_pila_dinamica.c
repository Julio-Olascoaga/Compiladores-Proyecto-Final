#include <stdio.h>
#include <stdlib.h>
typedef struct { int *datos; int tope; int capacidad; } Pila;
void iniciar(Pila *p) { p->capacidad = 2; p->tope = 0; p->datos = malloc(p->capacidad * sizeof(int)); }
void apilar(Pila *p, int x) {
    if (p->tope == p->capacidad) {
        p->capacidad *= 2;
        p->datos = realloc(p->datos, p->capacidad * sizeof(int));
    }
    p->datos[p->tope++] = x;
}
int desapilar(Pila *p) { return p->datos[--p->tope]; }
int vacia(const Pila *p) { return p->tope == 0; }
int evaluar_postfija(const char *e) {
    Pila p; iniciar(&p);
    for (; *e; e++) {
        if (*e >= '0' && *e <= '9') apilar(&p, *e - '0');
        else if (*e != ' ') {
            int b = desapilar(&p), a = desapilar(&p);
            switch (*e) {
                case '+': apilar(&p, a + b); break;
                case '-': apilar(&p, a - b); break;
                case '*': apilar(&p, a * b); break;
                case '/': apilar(&p, a / b); break;
            }
        }
    }
    int r = desapilar(&p);
    free(p.datos);
    return r;
}
int main(void) {
    Pila p;
    iniciar(&p);
    for (int i = 1; i <= 10; i++) apilar(&p, i * i);
    printf("capacidad=%d tope=%d\n", p.capacidad, p.tope);
    while (!vacia(&p)) printf("%d ", desapilar(&p));
    printf("\n");
    printf("postfija: %d %d\n", evaluar_postfija("3 4 + 2 *"), evaluar_postfija("9 3 / 5 2 - *"));
    free(p.datos);
    return 0;
}
