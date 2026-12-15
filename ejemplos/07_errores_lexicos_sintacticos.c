/*
 * Programa con errores léxicos y sintácticos intencionales.
 * La herramienta debe reportarlos todos y seguir analizando el resto.
 */
#include <stdio.h>

int main(void) {
    int año = 2025;                 /* identificador con «ñ»            */
    int octal = 09;                 /* dígito no válido en octal        */
    int total = 12abc;              /* constante mal formada            */
    float precio = 3.14.15;         /* dos puntos decimales             */
    char letra = '';                /* constante de carácter vacía      */
    int costo = 100 @ 3;            /* carácter no reconocido           */

    int x = 10                      /* falta punto y coma               */
    int y = 20;

    if (x > y {                     /* falta paréntesis de cierre       */
        printf("mayor\n");
    }

    for (int i = 0, i < 10; i++) {  /* coma en lugar de punto y coma    */
        y += i;
    }

    retunr 0;                       /* palabra reservada mal escrita    */
}
