#include <stdio.h>
#define MAXIMO 20
int main() {
    int n, i;
    float calif[MAXIMO], suma = 0, mayor;
    char nombre[30];
    printf("Nombre del grupo: ");
    scanf("%s", nombre);
    printf("Numero de alumnos: ");
    scanf("%d", &n);
    if (n <= 0 || n > MAXIMO) { printf("Cantidad invalida\n"); return 1; }
    for (i = 0; i < n; i++) {
        printf("Calificacion %d: ", i + 1);
        scanf("%f", &calif[i]);
        suma = suma + calif[i];
    }
    mayor = calif[0];
    for (i = 1; i < n; i++) if (calif[i] > mayor) mayor = calif[i];
    printf("\nGrupo %s: promedio %.2f, mayor %.1f\n", nombre, suma / n, mayor);
    return 0;
}
