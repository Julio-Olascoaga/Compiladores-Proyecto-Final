# Gramática reconocida por Prisma

Esta es la gramática del subconjunto de C que reconoce el analizador sintáctico (`compilador/sintactico.py`), escrita en notación EBNF:

* `{ X }` repetición cero o más veces · `[ X ]` opcional · `X | Y` alternativa
* Los terminales van entre comillas; `IDENT`, `CONSTANTE` y `CADENA` son tokens que entrega el analizador léxico.
* A la derecha se indica el método del analizador que implementa cada regla. En un analizador **descendente recursivo** cada no terminal es un método; la recursión entre métodos reproduce la recursión de la gramática.

La gramática está factorizada por la izquierda y no tiene recursión por la izquierda, de modo que es apta para el análisis LL: con uno o dos tokens de anticipación (`self.t`, `self.ver()`) se decide qué regla aplicar.

---

## 1. Unidad de traducción

```ebnf
programa            = { declaracion_externa } FIN ;                        (* programa *)

declaracion_externa = ";"                                                   (* declaracion_externa *)
                    | especificadores ";"
                    | especificadores declarador cuerpo_funcion
                    | especificadores lista_declaradores ";" ;

cuerpo_funcion      = bloque ;                                              (* definicion_funcion *)
lista_declaradores  = declarador_init { "," declarador_init } ;             (* lista_declaradores *)
declarador_init     = declarador [ "=" inicializador ] ;
```

Una definición de función se distingue de una declaración porque, después del primer declarador (de tipo función), sigue `{`.

## 2. Especificadores de declaración

```ebnf
especificadores     = especificador { especificador } ;                    (* especificadores *)
especificador       = almacenamiento | calificador | "inline" | "_Noreturn"
                    | tipo_basico | struct_union | enumeracion | NOMBRE_TYPEDEF ;

almacenamiento      = "typedef" | "extern" | "static" | "auto" | "register" ;
calificador         = "const" | "volatile" | "restrict" | "_Atomic" ;
tipo_basico         = "void" | "char" | "short" | "int" | "long" | "float" | "double"
                    | "signed" | "unsigned" | "_Bool" ;

struct_union        = ( "struct" | "union" ) [ IDENT ] "{" { miembro } "}"   (* especificador_struct *)
                    | ( "struct" | "union" ) IDENT ;
miembro             = especificadores [ declarador [ ":" expr_constante ]
                                        { "," declarador [ ":" expr_constante ] } ] ";" ;

enumeracion         = "enum" [ IDENT ] "{" enumerador { "," enumerador } [ "," ] "}"  (* especificador_enum *)
                    | "enum" IDENT ;
enumerador          = IDENT [ "=" expr_constante ] ;
```

Las combinaciones válidas de `tipo_basico` (por ejemplo `unsigned long long int`) se validan con una tabla en `_combinar_tipo`.

**Nombres de typedef.** `NOMBRE_TYPEDEF` es un identificador declarado antes con `typedef`. La gramática de C es ambigua sin esta información (`T * x;` puede ser una declaración o una multiplicación), por eso el analizador mantiene una tabla de nombres de tipo por ámbito (`ambitos_nombres`) y la consulta en `es_inicio_de_tipo`.

## 3. Declaradores

```ebnf
declarador          = { "*" { calificador } } declarador_directo ;          (* _declarador *)
declarador_directo  = ( IDENT | "(" declarador ")" ) { sufijo } ;            (* _declarador_directo *)
sufijo              = "[" [ expr_asignacion ] "]"                           (* _sufijo_arreglo *)
                    | "(" [ parametros ] ")" ;                               (* _sufijo_funcion *)
parametros          = "void" | parametro { "," parametro } [ "," "..." ] ;
parametro           = especificadores ( declarador | declarador_abstracto ) ;

declarador_abstracto = { "*" { calificador } } [ "(" declarador_abstracto ")" ] { sufijo } ;
nombre_tipo         = especificadores declarador_abstracto ;                (* nombre_de_tipo *)
```

Los declaradores se leen de adentro hacia afuera: en `int *a[3]` los sufijos se aplican antes que los punteros (*arreglo de 3 punteros a int*), mientras que en `int (*a)[3]` los paréntesis invierten el orden (*puntero a arreglo de 3 enteros*). El analizador construye el tipo con funciones de transformación que respetan ese orden.

## 4. Inicializadores

```ebnf
inicializador       = expr_asignacion
                    | "{" [ elemento { "," elemento } [ "," ] ] "}" ;       (* inicializador *)
elemento            = [ designador { designador } "=" ] inicializador ;     (* designado *)
designador          = "." IDENT | "[" expr_constante "]" ;
```

## 5. Sentencias

```ebnf
sentencia           = bloque                                                (* sentencia *)
                    | "if" "(" expresion ")" sentencia [ "else" sentencia ]  (* sentencia_if *)
                    | "while" "(" expresion ")" sentencia                     (* sentencia_while *)
                    | "do" sentencia "while" "(" expresion ")" ";"            (* sentencia_do *)
                    | "for" "(" ( declaracion | [ expresion ] ";" )           (* sentencia_for *)
                            [ expresion ] ";" [ expresion ] ")" sentencia
                    | "switch" "(" expresion ")" sentencia                    (* sentencia_switch *)
                    | "case" expr_constante ":" sentencia                     (* sentencia_case *)
                    | "default" ":" sentencia                                 (* sentencia_default *)
                    | "break" ";" | "continue" ";"
                    | "return" [ expresion ] ";"                              (* sentencia_return *)
                    | "goto" IDENT ";"
                    | IDENT ":" sentencia                                     (* etiqueta *)
                    | declaracion                                             (* declaracion_local, C99 *)
                    | [ expresion ] ";" ;

bloque              = "{" { sentencia } "}" ;                                 (* bloque *)
```

El `else` ambiguo («dangling else») se resuelve como exige C: se asocia con el `if` más cercano, porque `sentencia_if` consume el `else` en cuanto lo ve.

## 6. Expresiones

Un método por nivel de precedencia, del más bajo al más alto. Los operadores binarios del mismo nivel se agrupan por la izquierda con un ciclo (en lugar de recursión por la izquierda); la asignación y el operador condicional se agrupan por la derecha con recursión.

```ebnf
expresion           = expr_asignacion { "," expr_asignacion } ;                     (* expresion *)
expr_asignacion     = expr_condicional [ op_asignacion expr_asignacion ] ;          (* asignacion *)
op_asignacion       = "=" | "+=" | "-=" | "*=" | "/=" | "%=" | "<<=" | ">>=" | "&=" | "^=" | "|=" ;
expr_condicional    = o_logico [ "?" expresion ":" expr_condicional ] ;              (* condicional *)
expr_constante      = expr_condicional ;

o_logico            = y_logico      { "||" y_logico } ;                 (* binaria, nivel 0 *)
y_logico            = o_bits        { "&&" o_bits } ;                   (* nivel 1 *)
o_bits              = xor_bits      { "|"  xor_bits } ;                 (* nivel 2 *)
xor_bits            = y_bits        { "^"  y_bits } ;                   (* nivel 3 *)
y_bits              = igualdad      { "&"  igualdad } ;                 (* nivel 4 *)
igualdad            = relacional    { ( "==" | "!=" ) relacional } ;    (* nivel 5 *)
relacional          = desplazamiento { ( "<" | ">" | "<=" | ">=" ) desplazamiento } ;  (* nivel 6 *)
desplazamiento      = aditiva       { ( "<<" | ">>" ) aditiva } ;       (* nivel 7 *)
aditiva             = multiplicativa { ( "+" | "-" ) multiplicativa } ; (* nivel 8 *)
multiplicativa      = conversion    { ( "*" | "/" | "%" ) conversion } ; (* nivel 9 *)

conversion          = "(" nombre_tipo ")" conversion                    (* conversion *)
                    | "(" nombre_tipo ")" "{" … "}" { postfijo }        (* literal compuesto *)
                    | unaria ;
unaria              = ( "++" | "--" ) unaria                             (* unaria *)
                    | ( "&" | "*" | "+" | "-" | "~" | "!" ) conversion
                    | "sizeof" ( "(" nombre_tipo ")" | unaria )
                    | postfija ;
postfija            = primaria { postfijo } ;                            (* postfija *)
postfijo            = "[" expresion "]" | "(" [ expr_asignacion { "," expr_asignacion } ] ")"
                    | "." IDENT | "->" IDENT | "++" | "--" ;
primaria            = IDENT | CONSTANTE | CADENA { CADENA } | "(" expresion ")" ;   (* primaria *)
```

`NIVELES_BINARIOS` en `sintactico.py` contiene exactamente la tabla de los niveles 0 a 9.

## 7. Preprocesador (antes del análisis sintáctico)

```ebnf
directiva           = "#" ( "include" ( "<" ARCHIVO ">" | '"' ARCHIVO '"' )
                          | "define" IDENT [ "(" [ IDENT { "," IDENT } ] [ "..." ] ")" ] { token }
                          | "undef" IDENT
                          | ( "if" | "elif" ) expr_constante | "ifdef" IDENT | "ifndef" IDENT
                          | "else" | "endif" | "pragma" { token } | "error" { token }
                          | "line" { token } ) FIN_DE_LINEA ;
```

## 8. Gramática léxica (tokens)

```ebnf
identificador   = ( letra | "_" ) { letra | digito | "_" } ;
entero          = ( decimal | "0" octal* | "0x" hex+ ) [ sufijo_entero ] ;
decimal         = digito_no_cero { digito } ;
sufijo_entero   = ( "u" | "U" ) [ "l" | "L" | "ll" | "LL" ] | ( "l" | "L" | "ll" | "LL" ) [ "u" | "U" ] ;
real            = ( digitos "." [ digitos ] | "." digitos ) [ exponente ] [ "f" | "F" | "l" | "L" ]
                | digitos exponente [ "f" | "F" | "l" | "L" ] ;
exponente       = ( "e" | "E" ) [ "+" | "-" ] digitos ;
caracter        = [ "L" | "u" | "U" ] "'" ( car | escape ) { car | escape } "'" ;
cadena          = [ "L" | "u" | "U" | "u8" ] '"' { car | escape } '"' ;
escape          = "\" ( "n" | "t" | "r" | "0" | "\" | "'" | '"' | "a" | "b" | "f" | "v" | "?"
                      | octal octal? octal? | "x" hex+ ) ;
comentario      = "//" { cualquiera_menos_salto } | "/*" { cualquiera } "*/" ;
puntuacion      = "..." | "<<=" | ">>=" | "->" | "++" | "--" | "<<" | ">>" | "<=" | ">=" | "==" | "!="
                | "&&" | "||" | "+=" | "-=" | "*=" | "/=" | "%=" | "&=" | "^=" | "|=" | "##"
                | "+" | "-" | "*" | "/" | "%" | "=" | "<" | ">" | "!" | "&" | "|" | "^" | "~"
                | "?" | ":" | "." | "#" | "(" | ")" | "[" | "]" | "{" | "}" | ";" | "," ;
```

Las constantes numéricas se leen primero como «número de preprocesamiento» (dígitos, letras, puntos y signos tras `e`/`p`) y después se validan contra estas reglas; así `12abc` o `3.14.15` se reportan como **una** constante mal formada y no como varios tokens.
