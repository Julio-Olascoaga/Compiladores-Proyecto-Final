#include <stdio.h>
#include <string.h>
#define FILAS 4
#define LARGO 16
static int es_vocal(char c) { return strchr("aeiouAEIOU", c) != NULL; }
void a_mayusculas(char *s) { while (*s) { if (*s >= 'a' && *s <= 'z') *s -= 32; s++; } }
int main(void) {
    char ciudades[FILAS][LARGO] = {"Puebla", "Oaxaca", "Merida", "Toluca"};
    const char *p;
    int i, vocales, total = 0;
    unsigned int semilla = 12345u;
    for (i = 0; i < FILAS; i++) {
        vocales = 0;
        for (p = ciudades[i]; *p != '\0'; ++p)
            vocales += es_vocal(*p);
        total += vocales;
        a_mayusculas(ciudades[i]);
        printf("%-8s vocales=%d longitud=%zu\n", ciudades[i], vocales, strlen(ciudades[i]));
    }
    i = 5;
    while (i--) semilla = semilla * 1103515245u + 12345u;
    printf("total=%d semilla=%u\n", total, semilla % 1000);
    printf("%s\n", total > 10 ? "muchas" : "pocas");
    return 0;
}
