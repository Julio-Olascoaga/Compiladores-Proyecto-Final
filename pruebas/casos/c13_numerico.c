#include <stdio.h>
#include <math.h>
double raiz_newton(double x) {
    double r = x / 2;
    for (int i = 0; i < 20; i++) r = (r + x / r) / 2;
    return r;
}
double pi_leibniz(int terminos) {
    double suma = 0;
    int signo = 1;
    for (int k = 0; k < terminos; k++) { suma += signo / (2.0 * k + 1); signo = -signo; }
    return 4 * suma;
}
int main(void) {
    printf("%.6f %.6f\n", raiz_newton(2), sqrt(2));
    printf("pi ~ %.5f\n", pi_leibniz(10000));
    printf("%8.3f|%-8.2f|%+d|%05d|%e\n", 3.14159, 2.5, 42, 42, 12345.678);
    printf("%.2f %.2f %.2f\n", pow(2, 10), fabs(-3.5), floor(2.7) + ceil(2.1));
    printf("%g %g\n", 0.0001, 1e10);
    return 0;
}
