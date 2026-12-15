"""
Encabezados resumidos de la biblioteca estándar de C.

Cuando el programa escribe «#include <stdio.h>», el preprocesador inserta en
el flujo de tokens el texto que aparece aquí, exactamente como haría un
compilador real con el archivo del sistema. Así los prototipos de printf,
scanf, malloc, etc. pasan por las mismas fases (léxica, sintáctica y
semántica) que el código del usuario y quedan registrados en la tabla de
símbolos con su tipo correcto.

Los encabezados están simplificados: contienen las declaraciones que se usan
con más frecuencia en programas académicos, no la biblioteca completa.
"""
from __future__ import annotations

import re

ENCABEZADOS: dict[str, str] = {
    "stddef.h": """
typedef unsigned long size_t;
typedef long ptrdiff_t;
#define NULL ((void*)0)
""",
    "stdio.h": """
typedef unsigned long size_t;
typedef struct _IO_FILE FILE;
extern FILE *stdin;
extern FILE *stdout;
extern FILE *stderr;
#define NULL ((void*)0)
#define EOF (-1)
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define BUFSIZ 8192
int printf(const char *formato, ...);
int scanf(const char *formato, ...);
int fprintf(FILE *flujo, const char *formato, ...);
int fscanf(FILE *flujo, const char *formato, ...);
int sprintf(char *destino, const char *formato, ...);
int snprintf(char *destino, size_t n, const char *formato, ...);
int sscanf(const char *origen, const char *formato, ...);
int puts(const char *s);
int putchar(int c);
int getchar(void);
char *gets(char *s);
char *fgets(char *s, int n, FILE *flujo);
int fputs(const char *s, FILE *flujo);
int fgetc(FILE *flujo);
int getc(FILE *flujo);
int fputc(int c, FILE *flujo);
int putc(int c, FILE *flujo);
int ungetc(int c, FILE *flujo);
FILE *fopen(const char *ruta, const char *modo);
FILE *freopen(const char *ruta, const char *modo, FILE *flujo);
int fclose(FILE *flujo);
int fflush(FILE *flujo);
size_t fread(void *destino, size_t tam, size_t n, FILE *flujo);
size_t fwrite(const void *origen, size_t tam, size_t n, FILE *flujo);
int fseek(FILE *flujo, long desplazamiento, int origen);
long ftell(FILE *flujo);
void rewind(FILE *flujo);
int feof(FILE *flujo);
int ferror(FILE *flujo);
void perror(const char *s);
int remove(const char *ruta);
int rename(const char *anterior, const char *nuevo);
int scanf_s(const char *formato, ...);
int printf_s(const char *formato, ...);
int sprintf_s(char *destino, size_t n, const char *formato, ...);
char *gets_s(char *s, size_t n);
""",
    "stdlib.h": """
typedef unsigned long size_t;
#define NULL ((void*)0)
#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
#define RAND_MAX 2147483647
void *malloc(size_t tam);
void *calloc(size_t n, size_t tam);
void *realloc(void *p, size_t tam);
void free(void *p);
void exit(int estado);
void abort(void);
int atexit(void (*funcion)(void));
int atoi(const char *s);
long atol(const char *s);
double atof(const char *s);
long strtol(const char *s, char **fin, int base);
unsigned long strtoul(const char *s, char **fin, int base);
double strtod(const char *s, char **fin);
int rand(void);
void srand(unsigned int semilla);
int abs(int x);
long labs(long x);
int system(const char *comando);
char *getenv(const char *nombre);
void qsort(void *base, size_t n, size_t tam, int (*comparar)(const void *, const void *));
void *bsearch(const void *clave, const void *base, size_t n, size_t tam, int (*comparar)(const void *, const void *));
""",
    "string.h": """
typedef unsigned long size_t;
#define NULL ((void*)0)
size_t strlen(const char *s);
char *strcpy(char *destino, const char *origen);
char *strncpy(char *destino, const char *origen, size_t n);
char *strcat(char *destino, const char *origen);
char *strncat(char *destino, const char *origen, size_t n);
int strcmp(const char *a, const char *b);
int strncmp(const char *a, const char *b, size_t n);
char *strchr(const char *s, int c);
char *strrchr(const char *s, int c);
char *strstr(const char *s, const char *sub);
char *strtok(char *s, const char *delimitadores);
char *strdup(const char *s);
size_t strspn(const char *s, const char *acepta);
size_t strcspn(const char *s, const char *rechaza);
void *memcpy(void *destino, const void *origen, size_t n);
void *memmove(void *destino, const void *origen, size_t n);
void *memset(void *destino, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
int strcpy_s(char *destino, size_t n, const char *origen);
int strcat_s(char *destino, size_t n, const char *origen);
""",
    "math.h": """
#define M_PI 3.14159265358979323846
#define M_E 2.7182818284590452354
#define HUGE_VAL (1e308 * 10)
#define INFINITY (1e308 * 10)
#define NAN (0.0 / 0.0)
double sqrt(double x);
double cbrt(double x);
double pow(double base, double exponente);
double exp(double x);
double log(double x);
double log10(double x);
double log2(double x);
double sin(double x);
double cos(double x);
double tan(double x);
double asin(double x);
double acos(double x);
double atan(double x);
double atan2(double y, double x);
double sinh(double x);
double cosh(double x);
double tanh(double x);
double fabs(double x);
double ceil(double x);
double floor(double x);
double round(double x);
double trunc(double x);
double fmod(double x, double y);
double hypot(double x, double y);
float sqrtf(float x);
float powf(float base, float exponente);
float fabsf(float x);
""",
    "ctype.h": """
int isalpha(int c);
int isdigit(int c);
int isalnum(int c);
int isspace(int c);
int isupper(int c);
int islower(int c);
int ispunct(int c);
int isxdigit(int c);
int isprint(int c);
int iscntrl(int c);
int isgraph(int c);
int toupper(int c);
int tolower(int c);
""",
    "stdbool.h": """
#define bool _Bool
#define true 1
#define false 0
""",
    "time.h": """
typedef long time_t;
typedef long clock_t;
typedef unsigned long size_t;
#define CLOCKS_PER_SEC 1000000
#define NULL ((void*)0)
struct tm {
    int tm_sec; int tm_min; int tm_hour; int tm_mday; int tm_mon;
    int tm_year; int tm_wday; int tm_yday; int tm_isdst;
};
time_t time(time_t *t);
clock_t clock(void);
double difftime(time_t fin, time_t inicio);
struct tm *localtime(const time_t *t);
struct tm *gmtime(const time_t *t);
time_t mktime(struct tm *t);
char *ctime(const time_t *t);
char *asctime(const struct tm *t);
size_t strftime(char *s, size_t max, const char *formato, const struct tm *t);
""",
    "limits.h": """
#define CHAR_BIT 8
#define SCHAR_MIN (-128)
#define SCHAR_MAX 127
#define UCHAR_MAX 255
#define CHAR_MIN (-128)
#define CHAR_MAX 127
#define SHRT_MIN (-32768)
#define SHRT_MAX 32767
#define USHRT_MAX 65535
#define INT_MIN (-2147483647 - 1)
#define INT_MAX 2147483647
#define UINT_MAX 4294967295U
#define LONG_MIN (-9223372036854775807L - 1)
#define LONG_MAX 9223372036854775807L
#define ULONG_MAX 18446744073709551615UL
#define LLONG_MIN (-9223372036854775807LL - 1)
#define LLONG_MAX 9223372036854775807LL
""",
    "float.h": """
#define FLT_MAX 3.40282347e+38F
#define FLT_MIN 1.17549435e-38F
#define FLT_EPSILON 1.19209290e-07F
#define DBL_MAX 1.7976931348623157e+308
#define DBL_MIN 2.2250738585072014e-308
#define DBL_EPSILON 2.2204460492503131e-16
""",
    "stdint.h": """
typedef signed char int8_t;
typedef short int16_t;
typedef int int32_t;
typedef long int64_t;
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long uint64_t;
typedef long intptr_t;
typedef unsigned long uintptr_t;
#define INT8_MAX 127
#define INT16_MAX 32767
#define INT32_MAX 2147483647
#define INT64_MAX 9223372036854775807L
#define UINT8_MAX 255
#define UINT16_MAX 65535
#define UINT32_MAX 4294967295U
""",
    "assert.h": """
void assert(int expresion);
""",
    "errno.h": """
extern int errno;
#define EDOM 33
#define ERANGE 34
""",
    "locale.h": """
#define LC_ALL 6
#define LC_COLLATE 3
#define LC_CTYPE 0
#define LC_MONETARY 4
#define LC_NUMERIC 1
#define LC_TIME 2
char *setlocale(int categoria, const char *region);
""",
    "stdarg.h": """
typedef char *va_list;
void __prisma_va_start(va_list ap);
void *__prisma_va_arg(va_list ap);
#define va_start(ap, ultimo) __prisma_va_start(ap)
#define va_arg(ap, T) (*(T *)__prisma_va_arg(ap))
#define va_end(ap) __prisma_va_start(ap)
#define va_copy(destino, origen) ((destino) = (origen))
""",
    "conio.h": """
int getch(void);
int getche(void);
int _getch(void);
int kbhit(void);
void clrscr(void);
void gotoxy(int x, int y);
void textcolor(int color);
""",
    "unistd.h": """
unsigned int sleep(unsigned int segundos);
int usleep(unsigned int microsegundos);
""",
    "windows.h": """
typedef unsigned long DWORD;
typedef int BOOL;
void Sleep(DWORD milisegundos);
""",
}

# Encabezados que existen pero cuyo contenido no es relevante para el análisis.
ENCABEZADOS_SIN_CONTENIDO = {"iso646.h", "signal.h", "setjmp.h", "wchar.h", "complex.h",
                             "fenv.h", "inttypes.h", "tgmath.h", "malloc.h", "sys/types.h"}


def _indice_funciones() -> tuple[dict[str, str], dict[str, str]]:
    """Asocia cada función y macro con el encabezado que la declara."""
    funciones: dict[str, str] = {}
    macros: dict[str, str] = {}
    for nombre, texto in ENCABEZADOS.items():
        for linea in texto.splitlines():
            linea = linea.strip()
            if linea.startswith("#define"):
                m = re.match(r"#define\s+([A-Za-z_]\w*)", linea)
                if m and not m.group(1).startswith("__"):
                    macros.setdefault(m.group(1), nombre)
            elif linea.endswith(");") and not linea.startswith("typedef"):
                m = re.search(r"\b([A-Za-z_]\w*)\s*\(", linea)
                if m and not m.group(1).startswith("__"):
                    funciones.setdefault(m.group(1), nombre)
            elif linea.startswith("extern"):
                m = re.search(r"\b([A-Za-z_]\w*)\s*;", linea)
                if m:
                    funciones.setdefault(m.group(1), nombre)
    return funciones, macros


FUNCION_A_ENCABEZADO, MACRO_A_ENCABEZADO = _indice_funciones()


def prototipo_de(nombre: str) -> str | None:
    """Devuelve el texto de la declaración de una función de biblioteca."""
    encabezado = FUNCION_A_ENCABEZADO.get(nombre)
    if not encabezado:
        return None
    for linea in ENCABEZADOS[encabezado].splitlines():
        if re.search(rf"\b{re.escape(nombre)}\s*\(", linea) or re.search(rf"\b{re.escape(nombre)}\s*;", linea):
            return linea.strip()
    return None
