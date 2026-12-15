#include <stdio.h>
int main(void) {
    int a = 10, b = 3, c;
    unsigned int banderas = 0;
    a += b; a -= 1; a *= 2; a /= 3; a %= 5;
    printf("a=%d\n", a);
    b <<= 3; b >>= 1; b |= 1; b &= 0xD; b ^= 0x6;
    printf("b=%d\n", b);
    c = a++ + ++a;
    printf("c=%d a=%d\n", c, a);
    c = b-- - --b;
    printf("c=%d b=%d\n", c, b);
    banderas |= 1 << 3;
    banderas |= 1 << 0;
    banderas &= ~(1u << 0);
    printf("banderas=%u activo3=%d\n", banderas, (banderas >> 3) & 1);
    int x = 5, y = 0;
    y = x > 3 && x < 10;
    printf("y=%d !y=%d\n", y, !y);
    double d = 1.5;
    d *= 4; d -= 0.5; d /= 2;
    printf("d=%.3f\n", d);
    return 0;
}
