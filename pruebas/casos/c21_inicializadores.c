#include <stdio.h>
struct Punto { int x, y; };
struct Linea { struct Punto a, b; char etiqueta[8]; };
int main(void) {
    int m[2][3] = {1, 2, 3, 4, 5, 6};
    int v[8] = {[2] = 7, [5] = 9, 11};
    struct Linea l = {1, 2, 3, 4, "diag"};
    struct Linea k = {{5, 6}, .etiqueta = "k", .b.y = 8};
    struct Punto pts[] = {1, 2, 3, 4, 5, 6};
    char tabla[][4] = {"ab", "cd", "ef"};
    int n = sizeof pts / sizeof pts[0];
    for (int i = 0; i < 2; i++) for (int j = 0; j < 3; j++) printf("%d", m[i][j]);
    printf("\n");
    for (int i = 0; i < 8; i++) printf("%d ", v[i]);
    printf("\n%d %d %d %d %s\n", l.a.x, l.a.y, l.b.x, l.b.y, l.etiqueta);
    printf("%d %d %d %s\n", k.a.x, k.a.y, k.b.y, k.etiqueta);
    printf("%d puntos, ultimo (%d,%d) %s %s\n", n, pts[n-1].x, pts[n-1].y, tabla[0], tabla[2]);
    return 0;
}
