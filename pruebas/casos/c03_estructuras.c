#include <stdio.h>
typedef struct { double x, y; } Punto;
typedef struct { Punto esquina; double ancho, alto; char nombre[16]; } Rectangulo;
Punto trasladar(Punto p, double dx, double dy) { p.x += dx; p.y += dy; return p; }
double area(const Rectangulo *r) { return r->ancho * r->alto; }
int main(void) {
    Rectangulo figuras[3] = {
        {{0, 0}, 2, 3, "uno"},
        {{1.5, -2}, 4.5, 1, "dos"},
        {.esquina = {5, 5}, .ancho = 1, .alto = 1, .nombre = "tres"}
    };
    Punto p = {1, 2}, q;
    double total = 0;
    q = trasladar(p, 0.5, -1.0);
    printf("p=(%.1f, %.1f) q=(%.1f, %.1f)\n", p.x, p.y, q.x, q.y);
    for (int i = 0; i < 3; i++) {
        total += area(&figuras[i]);
        printf("%s: esquina (%.1f, %.1f) area %.2f\n", figuras[i].nombre,
               figuras[i].esquina.x, figuras[i].esquina.y, area(figuras + i));
    }
    figuras[1].esquina = q;
    printf("total=%.2f nueva esquina=%.1f sizeof=%d\n", total, figuras[1].esquina.x, (int) sizeof(Rectangulo));
    return 0;
}
