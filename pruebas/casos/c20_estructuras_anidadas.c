#include <stdio.h>
typedef struct { char nombre[20]; int edad; float promedio; } Alumno;
typedef struct { Alumno lista[5]; int cantidad; } Grupo;
void agregar(Grupo *g, const char *n, int e, float p) {
    Alumno *a = &g->lista[g->cantidad++];
    int i = 0;
    while (n[i] && i < 19) { a->nombre[i] = n[i]; i++; }
    a->nombre[i] = '\0';
    a->edad = e; a->promedio = p;
}
Alumno mejor(const Grupo *g) {
    Alumno m = g->lista[0];
    for (int i = 1; i < g->cantidad; i++) if (g->lista[i].promedio > m.promedio) m = g->lista[i];
    return m;
}
int main(void) {
    Grupo g = {0};
    agregar(&g, "Valeria", 20, 9.1f);
    agregar(&g, "Diego", 22, 8.7f);
    agregar(&g, "Ximena", 19, 9.6f);
    Alumno m = mejor(&g);
    printf("Mejor: %s (%d anios) %.1f\n", m.nombre, m.edad, m.promedio);
    float suma = 0;
    for (int i = 0; i < g.cantidad; i++) suma += g.lista[i].promedio;
    printf("Promedio del grupo: %.2f de %d alumnos\n", suma / g.cantidad, g.cantidad);
    return 0;
}
