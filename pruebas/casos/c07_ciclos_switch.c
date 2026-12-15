#include <stdio.h>
int main(void) {
    int i, j, total = 0;
    for (i = 0; i < 10; i++) {
        if (i == 2) continue;
        if (i == 8) break;
        for (j = 0; j < 10; j++) {
            if (j > i) break;
            if ((i + j) % 3 == 0) continue;
            total += i * j;
        }
    }
    printf("total=%d\n", total);
    i = 0;
    do { i += 3; } while (i < 20);
    printf("do-while: %d\n", i);
    for (i = 0; i < 6; i++) {
        switch (i) {
            case 0: printf("cero "); 
            case 1: printf("uno "); break;
            case 2: case 3: printf("dos-tres "); break;
            case 4: { int k = i * 10; printf("k=%d ", k); } break;
            default: printf("otro ");
        }
    }
    printf("\n");
    j = 100;
    while (j > 1) j = j % 2 == 0 ? j / 2 : 3 * j + 1;
    printf("collatz termina en %d\n", j);
    return 0;
}
