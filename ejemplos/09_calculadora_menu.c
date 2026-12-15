/*
 * Calculadora con menú: enum, switch, do-while, entrada con scanf y
 * operadores lógicos. Escriba los datos en «Entrada estándar» para
 * ejecutarla, por ejemplo:  1 8 5  4 9 0  4 9 3  0
 */
#include <stdio.h>

typedef enum { SALIR, SUMAR, RESTAR, MULTIPLICAR, DIVIDIR } Operacion;

int leer_entero(const char *mensaje, int *valor) {
    printf("%s", mensaje);
    return scanf("%d", valor) == 1;
}

int main(void) {
    int opcion, a, b;
    int operaciones = 0;

    do {
        printf("\n1) Sumar  2) Restar  3) Multiplicar  4) Dividir  0) Salir\n");
        if (!leer_entero("Opcion: ", &opcion))
            break;
        if (opcion == SALIR)
            break;
        if (opcion < SALIR || opcion > DIVIDIR) {
            printf("Opcion no valida\n");
            continue;
        }
        if (!leer_entero("a = ", &a) || !leer_entero("b = ", &b))
            break;

        switch ((Operacion) opcion) {
            case SUMAR:
                printf("%d + %d = %d\n", a, b, a + b);
                break;
            case RESTAR:
                printf("%d - %d = %d\n", a, b, a - b);
                break;
            case MULTIPLICAR:
                printf("%d * %d = %d\n", a, b, a * b);
                break;
            case DIVIDIR:
                if (b == 0) {
                    printf("No se puede dividir entre cero\n");
                    continue;
                }
                printf("%d / %d = %d (residuo %d)\n", a, b, a / b, a % b);
                break;
            default:
                break;
        }
        operaciones++;
    } while (opcion != SALIR);

    printf("Operaciones realizadas: %d\n", operaciones);
    return 0;
}
