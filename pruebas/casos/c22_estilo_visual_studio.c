#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <conio.h>
void main() {
    char nombre[20];
    int n, i;
    printf("Nombre: ");
    scanf_s("%s", nombre, 20);
    scanf_s("%d", &n);
    int v[n];
    for (i = 0; i < n; i++) v[i] = i * i;
    for (i = 0; i < n; i++) printf("%d ", v[i]);
    printf("\nHola %s\n", nombre);
    system("pause");
    getch();
}
