"""
Servidor HTTP de Prisma.

Expone el motor de análisis (backend) a la interfaz web (frontend) mediante
una pequeña API REST con JSON. Usa solo la biblioteca estándar de Python
(http.server), de modo que la herramienta funciona sin instalar nada y sin
conexión a Internet.

    GET  /                      interfaz gráfica (web/index.html)
    GET  /api/salud             estado del servidor
    GET  /api/ejemplos          lista de programas de ejemplo
    GET  /api/ejemplos/<nombre> código fuente de un ejemplo
    GET  /api/equipo            datos del equipo (equipo.json)
    POST /api/analizar          {"codigo": "...", "entrada": "...", "ejecutar": true}
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from compilador import __version__
from compilador.pipeline import analizar

RAIZ = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(RAIZ, "web")
EJEMPLOS = os.path.join(RAIZ, "ejemplos")
EQUIPO = os.path.join(RAIZ, "equipo.json")
MAXIMO_CUERPO = 2 * 1024 * 1024

mimetypes.add_type("font/otf", ".otf")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def listar_ejemplos() -> list[dict]:
    ejemplos = []
    if not os.path.isdir(EJEMPLOS):
        return ejemplos
    for nombre in sorted(os.listdir(EJEMPLOS)):
        if not nombre.endswith(".c"):
            continue
        with open(os.path.join(EJEMPLOS, nombre), encoding="utf-8", errors="replace") as f:
            texto = f.read()
        titulo = nombre[:-2].split("_", 1)[-1].replace("_", " ").capitalize()
        descripcion = ""
        m = re.match(r"\s*/\*+\s*(.*?)\*/", texto, re.S)
        if m:
            lineas = [re.sub(r"^\s*\*\s?", "", l).strip() for l in m.group(1).splitlines()]
            lineas = [l for l in lineas if l]
            if lineas:
                titulo = lineas[0].rstrip(".")
                descripcion = " ".join(lineas[1:])
        ejemplos.append({"archivo": nombre, "titulo": titulo, "descripcion": descripcion})
    return ejemplos


def leer_equipo() -> dict:
    try:
        with open(EQUIPO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Manejador(BaseHTTPRequestHandler):
    server_version = f"Prisma/{__version__}"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------ respuestas
    def _enviar(self, estado: int, cuerpo: bytes, tipo: str, cache: bool = False) -> None:
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _json(self, datos, estado: int = 200) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._enviar(estado, cuerpo, "application/json; charset=utf-8")

    def _error(self, estado: int, mensaje: str) -> None:
        self._json({"error": mensaje}, estado)

    def log_message(self, formato, *args):  # registro conciso en la consola
        pass

    # ------------------------------------------------------------ GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        ruta = unquote(urlparse(self.path).path)
        if ruta == "/api/salud":
            return self._json({"estado": "ok", "version": __version__})
        if ruta == "/api/ejemplos":
            return self._json(listar_ejemplos())
        if ruta.startswith("/api/ejemplos/"):
            nombre = os.path.basename(ruta[len("/api/ejemplos/"):])
            archivo = os.path.join(EJEMPLOS, nombre)
            if not nombre.endswith(".c") or not os.path.isfile(archivo):
                return self._error(404, "Ejemplo no encontrado")
            with open(archivo, encoding="utf-8", errors="replace") as f:
                return self._json({"archivo": nombre, "codigo": f.read()})
        if ruta == "/api/equipo":
            return self._json(leer_equipo())
        return self._estatico(ruta)

    def _estatico(self, ruta: str) -> None:
        if ruta in ("", "/"):
            ruta = "/index.html"
        destino = os.path.normpath(os.path.join(WEB, ruta.lstrip("/")))
        if not destino.startswith(WEB + os.sep) or not os.path.isfile(destino):
            return self._error(404, "Recurso no encontrado")
        tipo = mimetypes.guess_type(destino)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo in ("application/javascript", "image/svg+xml"):
            tipo += "; charset=utf-8"
        with open(destino, "rb") as f:
            self._enviar(200, f.read(), tipo, cache="/fuentes/" in ruta)

    # ------------------------------------------------------------ POST
    def do_POST(self):
        ruta = urlparse(self.path).path
        if ruta != "/api/analizar":
            return self._error(404, "Ruta no encontrada")
        try:
            largo = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._error(400, "Longitud no válida")
        if largo > MAXIMO_CUERPO:
            return self._error(413, "El programa es demasiado grande")
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8") or "{}")
        except (UnicodeDecodeError, ValueError):
            return self._error(400, "La solicitud no es JSON válido")
        codigo = datos.get("codigo", "")
        if not isinstance(codigo, str):
            return self._error(400, "El campo «codigo» debe ser texto")
        entrada = datos.get("entrada", "") if isinstance(datos.get("entrada", ""), str) else ""
        ejecutar = bool(datos.get("ejecutar", True))
        inicio = time.perf_counter()
        try:
            resultado = analizar(codigo, entrada, ejecutar)
        except Exception as exc:  # último recurso: el servidor nunca se cae
            traceback.print_exc()
            return self._error(500, f"Error interno: {type(exc).__name__}: {exc}")
        ms = (time.perf_counter() - inicio) * 1000
        r = resultado["resumen"]
        print(f"  análisis  {r['lineas']:>4} líneas  {r['errores']:>2} errores  "
              f"{r['advertencias']:>2} advertencias  {ms:7.1f} ms", flush=True)
        self._json(resultado)


def iniciar(puerto: int = 8765, abrir_navegador: bool = True, anfitrion: str = "127.0.0.1") -> None:
    threading.stack_size(64 * 1024 * 1024)      # recursión profunda en programas grandes
    sys.setrecursionlimit(20000)
    servidor = None
    for intento in range(20):
        try:
            servidor = ThreadingHTTPServer((anfitrion, puerto + intento), Manejador)
            puerto = puerto + intento
            break
        except OSError:
            continue
    if servidor is None:
        print("No se encontró un puerto libre entre", puerto, "y", puerto + 19)
        sys.exit(1)
    servidor.daemon_threads = True
    url = f"http://{anfitrion}:{puerto}/"
    print(f"\n  Prisma {__version__} · Analizador de código C")
    print(f"  Interfaz disponible en {url}")
    print("  Presione Ctrl+C para detener el servidor.\n", flush=True)
    if abrir_navegador:
        import webbrowser
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n  Servidor detenido.")
    finally:
        servidor.server_close()
