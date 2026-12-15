#include <stdio.h>
#define MAX 4
double determinante(double m[MAX][MAX], int n) {
    if (n == 1) return m[0][0];
    if (n == 2) return m[0][0] * m[1][1] - m[0][1] * m[1][0];
    double det = 0, sub[MAX][MAX];
    int signo = 1;
    for (int c = 0; c < n; c++) {
        for (int i = 1; i < n; i++) {
            int k = 0;
            for (int j = 0; j < n; j++) {
                if (j == c) continue;
                sub[i - 1][k++] = m[i][j];
            }
        }
        det += signo * m[0][c] * determinante(sub, n - 1);
        signo = -signo;
    }
    return det;
}
int main(void) {
    double a[MAX][MAX] = {{2, -1, 0, 3}, {1, 4, -2, 0}, {0, 5, 1, -1}, {3, 0, 2, 1}};
    double b[MAX][MAX] = {{1, 2}, {3, 4}};
    printf("det(a) = %.2f\n", determinante(a, 4));
    printf("det(b) = %.2f\n", determinante(b, 2));
    return 0;
}
