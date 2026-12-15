/*
 * Registro de calificaciones de un grupo.
 * Ejemplo básico: variables, arreglos, ciclos, condicionales y funciones.
 */
#include <stdio.h>

#define ALUMNOS 6
#define APROBATORIA 6.0

double promedio(const double calificaciones[], int n) {
    double suma = 0.0;
    int i;
    for (i = 0; i < n; i++) {
        suma += calificaciones[i];
    }
    return n > 0 ? suma / n : 0.0;
}

int contar_aprobados(const double calificaciones[], int n) {
    int aprobados = 0;
    for (int i = 0; i < n; i++)
        if (calificaciones[i] >= APROBATORIA)
            aprobados++;
    return aprobados;
}

char letra(double calificacion) {
    if (calificacion >= 9.0)
        return 'A';
    else if (calificacion >= 8.0)
        return 'B';
    else if (calificacion >= 7.0)
        return 'C';
    else if (calificacion >= APROBATORIA)
        return 'D';
    return 'F';
}

int main(void) {
    double grupo[ALUMNOS] = {9.5, 7.2, 5.8, 8.4, 6.0, 4.9};
    double maxima = grupo[0];
    int posicion = 0;

    for (int i = 1; i < ALUMNOS; i++) {
        if (grupo[i] > maxima) {
            maxima = grupo[i];
            posicion = i;
        }
    }

    printf("Promedio del grupo: %.2f\n", promedio(grupo, ALUMNOS));
    printf("Aprobados: %d de %d\n", contar_aprobados(grupo, ALUMNOS), ALUMNOS);
    printf("Mejor calificacion: %.1f (alumno %d)\n", maxima, posicion + 1);

    for (int i = 0; i < ALUMNOS; i++)
        printf("Alumno %d: %.1f -> %c\n", i + 1, grupo[i], letra(grupo[i]));

    return 0;
}
