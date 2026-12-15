#include <stdio.h>
#include <stdlib.h>
struct Nodo { int valor; struct Nodo *izq, *der; };
struct Nodo *insertar(struct Nodo *raiz, int valor) {
    if (!raiz) {
        struct Nodo *n = malloc(sizeof *n);
        n->valor = valor; n->izq = n->der = NULL;
        return n;
    }
    if (valor < raiz->valor) raiz->izq = insertar(raiz->izq, valor);
    else raiz->der = insertar(raiz->der, valor);
    return raiz;
}
void inorden(struct Nodo *r) { if (r) { inorden(r->izq); printf("%d ", r->valor); inorden(r->der); } }
int altura(struct Nodo *r) {
    if (r == NULL) return 0;
    int a = altura(r->izq), b = altura(r->der);
    return 1 + (a > b ? a : b);
}
int contar(struct Nodo *r) { return r ? 1 + contar(r->izq) + contar(r->der) : 0; }
int main(void) {
    int valores[] = {50, 30, 70, 20, 40, 60, 80, 35, 45, 65};
    struct Nodo *raiz = NULL;
    for (unsigned i = 0; i < sizeof valores / sizeof valores[0]; i++)
        raiz = insertar(raiz, valores[i]);
    inorden(raiz);
    printf("\naltura=%d nodos=%d\n", altura(raiz), contar(raiz));
    return 0;
}
