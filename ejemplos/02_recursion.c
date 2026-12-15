/*
 * Funciones recursivas clásicas.
 * Factorial, Fibonacci, potencia rápida, máximo común divisor y Torres de Hanoi.
 */
#include <stdio.h>

long factorial(int n) {
    if (n <= 1)
        return 1;
    return n * factorial(n - 1);
}

int fibonacci(int n) {
    return n < 2 ? n : fibonacci(n - 1) + fibonacci(n - 2);
}

long potencia(long base, int exponente) {
    if (exponente == 0)
        return 1;
    long mitad = potencia(base, exponente / 2);
    if (exponente % 2 == 0)
        return mitad * mitad;
    return base * mitad * mitad;
}

int mcd(int a, int b) {
    while (b != 0) {
        int resto = a % b;
        a = b;
        b = resto;
    }
    return a;
}

int movimientos = 0;

void hanoi(int discos, char origen, char destino, char auxiliar) {
    if (discos == 0)
        return;
    hanoi(discos - 1, origen, auxiliar, destino);
    movimientos++;
    if (discos == 3)
        printf("Mover disco %d de %c a %c\n", discos, origen, destino);
    hanoi(discos - 1, auxiliar, destino, origen);
}

int main(void) {
    for (int i = 0; i <= 10; i += 2)
        printf("%2d! = %ld\n", i, factorial(i));

    printf("Fibonacci(20) = %d\n", fibonacci(20));
    printf("3^13 = %ld\n", potencia(3, 13));
    printf("mcd(1071, 462) = %d\n", mcd(1071, 462));

    hanoi(5, 'A', 'C', 'B');
    printf("Movimientos para 5 discos: %d\n", movimientos);
    return 0;
}
