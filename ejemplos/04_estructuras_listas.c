/*
 * Estructuras, punteros y memoria dinámica.
 * Una lista enlazada ordenada de productos de inventario.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Producto {
    int clave;
    char nombre[24];
    double precio;
    struct Producto *siguiente;
} Producto;

Producto *crear(int clave, const char *nombre, double precio) {
    Producto *p = (Producto *) malloc(sizeof(Producto));
    if (p == NULL)
        return NULL;
    p->clave = clave;
    strcpy(p->nombre, nombre);
    p->precio = precio;
    p->siguiente = NULL;
    return p;
}

Producto *insertar_ordenado(Producto *cabeza, Producto *nuevo) {
    if (cabeza == NULL || nuevo->clave < cabeza->clave) {
        nuevo->siguiente = cabeza;
        return nuevo;
    }
    Producto *actual = cabeza;
    while (actual->siguiente != NULL && actual->siguiente->clave < nuevo->clave)
        actual = actual->siguiente;
    nuevo->siguiente = actual->siguiente;
    actual->siguiente = nuevo;
    return cabeza;
}

double valor_total(const Producto *p) {
    double total = 0;
    for (; p != NULL; p = p->siguiente)
        total += p->precio;
    return total;
}

void liberar(Producto *p) {
    while (p != NULL) {
        Producto *siguiente = p->siguiente;
        free(p);
        p = siguiente;
    }
}

int main(void) {
    Producto *inventario = NULL;
    inventario = insertar_ordenado(inventario, crear(30, "Teclado", 450.0));
    inventario = insertar_ordenado(inventario, crear(10, "Monitor", 3299.9));
    inventario = insertar_ordenado(inventario, crear(20, "Raton", 199.5));
    inventario = insertar_ordenado(inventario, crear(5, "Cable HDMI", 89.0));

    int n = 0;
    for (Producto *p = inventario; p != NULL; p = p->siguiente) {
        printf("[%02d] %-12s $%9.2f\n", p->clave, p->nombre, p->precio);
        n++;
    }
    printf("%d productos, valor total: $%.2f\n", n, valor_total(inventario));
    liberar(inventario);
    return 0;
}
