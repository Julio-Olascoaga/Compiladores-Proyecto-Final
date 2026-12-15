#include <stdio.h>
int main(void) {
    char c = 'A';
    int i = c + 2;
    double d = 7 / 2;
    double e = 7 / 2.0;
    int trunc = (int) 9.99;
    int negativo = -7 / 2, resto = -7 % 3;
    unsigned char uc = 250;
    float f = 1.0f / 3;
    long grande = 2147483647L + 1;
    short s = (short) 70000;
    printf("%c %d %c\n", c, i, (char) i);
    printf("%.2f %.2f %d %d %d\n", d, e, trunc, negativo, resto);
    uc = uc + 10;
    printf("uc=%d f=%.4f grande=%ld s=%d\n", uc, f, grande, s);
    for (c = 'a'; c <= 'e'; c++) printf("%c=%d ", c, c);
    printf("\n%d %d\n", 'z' - 'a', '7' - '0');
    printf("%.3f %d\n", (double) 1 / 8, (int)(2.5 * 4));
    return 0;
}
