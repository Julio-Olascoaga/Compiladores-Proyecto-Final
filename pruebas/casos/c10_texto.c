#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define PALABRAS 5
void ordenar(char nombres[][12], int n) {
    char temp[12];
    for (int i = 0; i < n - 1; i++)
        for (int j = i + 1; j < n; j++)
            if (strcmp(nombres[i], nombres[j]) > 0) {
                strcpy(temp, nombres[i]);
                strcpy(nombres[i], nombres[j]);
                strcpy(nombres[j], temp);
            }
}
int contar_palabras(const char *s) {
    int n = 0, dentro = 0;
    while (*s) {
        if (*s == ' ' || *s == ',') dentro = 0;
        else if (!dentro) { dentro = 1; n++; }
        s++;
    }
    return n;
}
int main(void) {
    char nombres[PALABRAS][12] = {"Sofia", "Andres", "Lucia", "Bruno", "Mateo"};
    char buffer[64];
    int numero = atoi("1234") + 1;
    ordenar(nombres, PALABRAS);
    for (int i = 0; i < PALABRAS; i++) printf("%d. %s\n", i + 1, nombres[i]);
    sprintf(buffer, "%s-%d-%c", nombres[0], numero, nombres[4][0]);
    printf("buffer=%s largo=%d\n", buffer, (int) strlen(buffer));
    printf("palabras=%d\n", contar_palabras("hola, mundo   de los compiladores"));
    strcat(buffer, "!");
    printf("%s %d\n", buffer, strncmp(buffer, "Andres", 6));
    return 0;
}
