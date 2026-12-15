/*
 * Manejo de cadenas de caracteres.
 * Longitud, inversión, palíndromos, conteo de vocales y cifrado César.
 */
#include <stdio.h>
#include <string.h>
#include <ctype.h>

int longitud(const char *s) {
    int n = 0;
    while (s[n] != '\0')
        n++;
    return n;
}

void invertir(char *s) {
    int i = 0, j = longitud(s) - 1;
    while (i < j) {
        char c = s[i];
        s[i++] = s[j];
        s[j--] = c;
    }
}

int es_palindromo(const char *s) {
    int i = 0, j = (int) strlen(s) - 1;
    while (i < j) {
        while (i < j && !isalpha(s[i])) i++;
        while (i < j && !isalpha(s[j])) j--;
        if (tolower(s[i]) != tolower(s[j]))
            return 0;
        i++;
        j--;
    }
    return 1;
}

int contar_vocales(const char *s) {
    int total = 0;
    for (; *s; s++) {
        switch (tolower(*s)) {
            case 'a': case 'e': case 'i': case 'o': case 'u':
                total++;
                break;
            default:
                break;
        }
    }
    return total;
}

void cesar(char *s, int desplazamiento) {
    for (int i = 0; s[i]; i++) {
        if (isupper(s[i]))
            s[i] = (char) ('A' + (s[i] - 'A' + desplazamiento) % 26);
        else if (islower(s[i]))
            s[i] = (char) ('a' + (s[i] - 'a' + desplazamiento) % 26);
    }
}

int main(void) {
    char frase[64] = "Compiladores";
    char mensaje[] = "Hola Mundo";
    const char *candidatos[] = {"Anita lava la tina", "Reconocer", "Analizador"};

    printf("Longitud de \"%s\": %d\n", frase, longitud(frase));
    invertir(frase);
    printf("Invertida: %s\n", frase);

    for (int i = 0; i < 3; i++)
        printf("\"%s\" %s palindromo\n", candidatos[i], es_palindromo(candidatos[i]) ? "es" : "no es");

    printf("Vocales en \"%s\": %d\n", mensaje, contar_vocales(mensaje));
    cesar(mensaje, 3);
    printf("Cifrado Cesar (+3): %s\n", mensaje);
    return 0;
}
