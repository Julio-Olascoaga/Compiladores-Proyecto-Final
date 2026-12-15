#include <stdio.h>
enum Color { ROJO, VERDE = 5, AZUL, NEGRO = VERDE * 3 };
typedef enum { LUNES = 1, MARTES, MIERCOLES } Dia;
union Valor { int entero; char bytes[4]; };
typedef unsigned long Tamano;
const char *nombre_color(enum Color c) {
    switch (c) {
        case ROJO: return "rojo";
        case VERDE: return "verde";
        case AZUL: return "azul";
        default: return "otro";
    }
}
int main(void) {
    union Valor v;
    Dia hoy = MIERCOLES;
    Tamano t = sizeof(union Valor) + sizeof(enum Color) + sizeof(double[3]);
    v.entero = 0;
    v.bytes[0] = 65;
    printf("%d %d %d %d\n", ROJO, VERDE, AZUL, NEGRO);
    printf("%s %s %s\n", nombre_color(AZUL), nombre_color(ROJO), nombre_color(NEGRO));
    printf("hoy=%d tam=%lu char=%d short=%d long=%d ptr=%d\n", hoy, t, (int)sizeof(char),
           (int)sizeof(short), (int)sizeof(long), (int)sizeof(int *));
    printf("byte0=%d\n", v.bytes[0]);
    return 0;
}
