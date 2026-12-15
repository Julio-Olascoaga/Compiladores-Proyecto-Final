#include <stdio.h>
void copiar(char *destino, const char *origen) { while ((*destino++ = *origen++)) ; }
int largo(const char *s) { const char *p = s; while (*p) p++; return (int)(p - s); }
void invertir_numero(int n) {
    for (;;) {
        putchar('0' + n % 10);
        n /= 10;
        if (n == 0) break;
    }
    putchar('\n');
}
int main(void) {
    char a[32], b[] = "compilador";
    int frecuencia[26] = {0};
    copiar(a, b);
    printf("%s %d\n", a, largo(a));
    for (char *p = a; *p; ++p) frecuencia[*p - 'a']++;
    for (int i = 0; i < 26; i++) if (frecuencia[i]) printf("%c:%d ", 'a' + i, frecuencia[i]);
    printf("\n");
    invertir_numero(12345);
    return 0;
}
