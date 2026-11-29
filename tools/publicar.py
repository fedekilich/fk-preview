# -*- coding: utf-8 -*-
"""Pasa el sitio a producción (fedekilich.com).

    python3 tools/publicar.py             # prepara y muestra qué cambiaría
    python3 tools/publicar.py --commit    # además lo deja commiteado

El flujo es: este repo (fk-preview) es el lugar de prueba; producción es el
repo fedekilich.github.io, clonado en la carpeta .produccion/. El script copia
ahí solo los archivos del sitio, tal como están commiteados acá, y les saca el
bloqueo a buscadores. Lo que producción tenga por su cuenta (los PDF, la carpeta
de Italica 90, la publicación automática) no se toca.

NUNCA publica: para eso, después de revisar, `git -C .produccion push`.

La primera vez hay que clonar producción:
    git clone https://github.com/fedekilich/fedekilich.github.io.git .produccion
"""
import re, subprocess, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REPO_PRODUCCION = "fedekilich.github.io"
MANIFIESTO = "publicado.txt"   # qué archivos puso este script la última vez
BLOQUEO = re.compile(rb'<meta name="robots" content="noindex[^"]*">\r?\n')


def git(carpeta, *args):
    return subprocess.run(["git", "-C", str(carpeta), *args], capture_output=True, check=True).stdout


def es_del_sitio(ruta):
    """Lo que se publica: las páginas, assets/, data/ y los archivos para
    buscadores. Quedan afuera las herramientas y el archivo de textos."""
    if "/" in ruta:
        return ruta.startswith(("assets/", "data/"))
    return ruta.endswith(".html") or ruta in ("robots.txt", "sitemap.xml")


def contenido(ruta):
    """El archivo como está commiteado. Las páginas salen sin `noindex`, salvo
    la 404, que no tiene que aparecer en buscadores."""
    datos = git(RAIZ, "show", f"HEAD:{ruta}")
    if ruta.endswith(".html") and ruta != "404.html":
        datos, n = BLOQUEO.subn(b"", datos)
        if n != 1 or b"noindex" in datos:
            sys.exit(f"{ruta}: no pude sacar el bloqueo a buscadores; no publiqué nada.")
    return datos


def main():
    destino = RAIZ / ".produccion"
    if "--destino" in sys.argv:   # para probar contra otra carpeta
        destino = Path(sys.argv[sys.argv.index("--destino") + 1]).resolve()
    if not (destino / ".git").is_dir():
        sys.exit(f"Falta el clon de producción en {destino} (ver las instrucciones del script).")
    if "--destino" not in sys.argv:
        origen = git(destino, "remote", "get-url", "origin").decode()
        if REPO_PRODUCCION not in origen:
            sys.exit(f"{destino} no es el repo de producción: su origen es {origen.strip()}")
    if git(destino, "status", "--porcelain").strip():
        sys.exit("El clon de producción tiene cambios sin commitear; revisalos antes.")
    if git(RAIZ, "status", "--porcelain", "--untracked-files=no").strip():
        sys.exit("Hay cambios sin commitear acá: producción recibe solo lo commiteado.")

    rutas = git(RAIZ, "ls-files", "-z").decode().split("\0")
    sitio = {r: contenido(r) for r in rutas if r and es_del_sitio(r)}

    lista = destino / MANIFIESTO
    anteriores = set(lista.read_text(encoding="utf-8").split("\n")) - {""} if lista.exists() else set()
    for ruta in sorted(anteriores - set(sitio)):
        (destino / ruta).unlink(missing_ok=True)
    for ruta, datos in sitio.items():
        archivo = destino / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_bytes(datos)
    lista.write_text("".join(f"{r}\n" for r in sorted(sitio)), encoding="utf-8")

    git(destino, "add", "--all")
    cambios = git(destino, "diff", "--cached", "--name-status").decode().splitlines()
    if not cambios:
        print("Producción ya está igual: no hay nada que publicar.")
        return
    cuenta = {}
    for linea in cambios:
        cuenta[linea[0]] = cuenta.get(linea[0], 0) + 1
    nombres = {"A": "nuevos", "M": "modificados", "D": "borrados"}
    print(f"{len(sitio)} archivos del sitio.",
          " · ".join(f"{n} {nombres.get(k, k)}" for k, n in sorted(cuenta.items())))
    for linea in cambios:
        if linea[0] in "MD":
            print("  ", linea)

    if "--commit" in sys.argv:
        version = git(RAIZ, "log", "-1", "--format=%h %s").decode().strip()
        # Firma con el mismo autor que este repo: el clon no trae uno propio
        autor = []
        for clave in ("user.name", "user.email"):
            autor += ["-c", f"{clave}={git(RAIZ, 'config', clave).decode().strip()}"]
        git(destino, *autor, "commit", "-q", "-m", f"Publica el portfolio: {version}")
        print("\nCommiteado en producción. Para publicar: git -C .produccion push")
    else:
        # Simulacro: producción queda como estaba
        git(destino, "reset", "-q", "--hard", "HEAD")
        git(destino, "clean", "-qfd")
        print("\nSimulacro: no quedó nada cambiado. Para dejarlo listo: --commit")


if __name__ == "__main__":
    main()
