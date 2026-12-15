#include <stdio.h>
#define LIMITE 100
int main(void) {
    int criba[LIMITE + 1];
    unsigned int mascara = 0u;
    int i, j, cuenta = 0;
    for (i = 0; i <= LIMITE; i++) criba[i] = 1;
    criba[0] = criba[1] = 0;
    for (i = 2; i * i <= LIMITE; i++)
        if (criba[i])
            for (j = i * i; j <= LIMITE; j += i)
                criba[j] = 0;
    for (i = 2; i <= LIMITE; i++)
        if (criba[i]) {
            cuenta++;
            if (i < 32) mascara |= 1u << i;
            printf("%d ", i);
        }
    printf("\nprimos: %d mascara: %u hex: %x\n", cuenta, mascara, mascara);
    printf("bits: %d %d %d %d\n", 0xF0 & 0x3C, 0xF0 | 0x0F, 0xFF ^ 0x0F, ~5);
    printf("desplazamientos: %d %d %d\n", 1 << 10, -64 >> 2, 1000 >> 3);
    return 0;
}
