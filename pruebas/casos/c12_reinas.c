#include <stdio.h>
#define N 6
int tablero[N];
int soluciones = 0;
int es_segura(int fila, int col) {
    for (int i = 0; i < fila; i++) {
        int c = tablero[i];
        if (c == col || c - col == fila - i || col - c == fila - i) return 0;
    }
    return 1;
}
void resolver(int fila) {
    if (fila == N) {
        soluciones++;
        if (soluciones == 1) {
            for (int i = 0; i < N; i++) {
                for (int j = 0; j < N; j++) putchar(tablero[i] == j ? 'Q' : '.');
                putchar('\n');
            }
        }
        return;
    }
    for (int col = 0; col < N; col++)
        if (es_segura(fila, col)) { tablero[fila] = col; resolver(fila + 1); }
}
int main(void) { resolver(0); printf("soluciones para %d reinas: %d\n", N, soluciones); return 0; }
