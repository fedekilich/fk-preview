# -*- coding: utf-8 -*-
"""Genera las versiones livianas de las imágenes grandes.

    python3 tools/generar-imagenes.py

Por cada imagen de assets/img/cases/ de 1500 px de ancho o más crea al lado una
copia de 1200 px (nombre-1200.webp) y escribe data/variantes.js, que es lo que
el sitio mira para ofrecerle la copia a las pantallas chicas. Una imagen sin
copia se muestra como siempre. Correrlo de nuevo después de sumar o cambiar
imágenes: solo rehace lo que cambió.

Usa Google Chrome sin ventana para reducir las imágenes; no instala nada.
"""
import base64, glob, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
ANCHO_MINIMO = 1500   # desde qué ancho vale la pena una copia
ANCHO_COPIA = 1200    # alcanza para un teléfono de 400 px a triple densidad
CALIDAD = 0.82
AHORRO_MINIMO = 0.75  # la copia se guarda si pesa menos que esto del original
LOTE = 10


def anchos(rutas):
    salida = subprocess.run(["sips", "-g", "pixelWidth", *map(str, rutas)],
                            capture_output=True, text=True, check=True).stdout
    resultado, actual = {}, None
    for linea in salida.splitlines():
        if linea.startswith("/"):
            actual = Path(linea.strip())
        elif "pixelWidth" in linea:
            resultado[actual] = int(linea.split()[-1])
    return resultado


def copia_de(ruta):
    return ruta.with_name(f"{ruta.stem}-{ANCHO_COPIA}.webp")


def reducir(rutas, carpeta):
    """Devuelve {ruta: bytes de la copia} para un grupo de imágenes."""
    imagenes = "".join(f'<img src="{r.as_uri()}">' for r in rutas)
    pagina = carpeta / "lote.html"
    pagina.write_text(f"""<!doctype html><meta charset="utf-8">{imagenes}<pre id="s"></pre>
<script>
onload = () => {{
  const salida = [...document.images].map((img) => {{
    const lienzo = document.createElement("canvas");
    lienzo.width = {ANCHO_COPIA};
    lienzo.height = Math.round(img.naturalHeight * {ANCHO_COPIA} / img.naturalWidth);
    const ctx = lienzo.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, 0, 0, lienzo.width, lienzo.height);
    return lienzo.toDataURL("image/webp", {CALIDAD});
  }});
  document.getElementById("s").textContent = salida.join("\\n");
  document.querySelectorAll("img, script").forEach((n) => n.remove());
}};
</script>""", encoding="utf-8")
    dom = subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={carpeta / 'perfil'}",
         "--allow-file-access-from-files", "--dump-dom", pagina.as_uri()],
        capture_output=True, text=True, check=True, timeout=180).stdout
    datos = re.findall(r"data:image/webp;base64,([A-Za-z0-9+/=]+)", dom)
    if len(datos) != len(rutas):
        sys.exit(f"Chrome devolvió {len(datos)} imágenes de {len(rutas)}; no escribí nada de este lote.")
    return {r: base64.b64decode(d) for r, d in zip(rutas, datos)}


def main():
    if not os.path.exists(CHROME):
        sys.exit("Hace falta Google Chrome en /Applications.")
    todas = sorted(Path(p) for p in glob.glob(str(RAIZ / "assets/img/cases/**/*"), recursive=True)
                   if re.search(r"\.(webp|jpg|jpeg|png)$", p) and not p.endswith(f"-{ANCHO_COPIA}.webp"))
    grandes = {r: a for r, a in anchos(todas).items() if a >= ANCHO_MINIMO}

    pendientes = [r for r in grandes
                  if not copia_de(r).exists() or copia_de(r).stat().st_mtime < r.stat().st_mtime]
    carpeta = Path(tempfile.mkdtemp(prefix="fk-img-"))
    nuevas = 0
    try:
        for i in range(0, len(pendientes), LOTE):
            for ruta, datos in reducir(pendientes[i:i + LOTE], carpeta).items():
                if len(datos) < ruta.stat().st_size * AHORRO_MINIMO:
                    copia_de(ruta).write_bytes(datos)
                    nuevas += 1
                elif copia_de(ruta).exists():
                    copia_de(ruta).unlink()
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)

    # Copias cuyo original ya no está o dejó de ser grande
    vigentes = {copia_de(r) for r in grandes}
    for p in glob.glob(str(RAIZ / f"assets/img/cases/**/*-{ANCHO_COPIA}.webp"), recursive=True):
        if Path(p) not in vigentes:
            os.remove(p)

    mapa = {r.relative_to(RAIZ).as_posix(): a for r, a in grandes.items() if copia_de(r).exists()}
    (RAIZ / "data/variantes.js").write_text(
        "// GENERADO por tools/generar-imagenes.py. No editar a mano.\n"
        "// Imágenes que tienen una copia liviana al lado, con su ancho original.\n\n"
        f"export const ANCHO_COPIA = {ANCHO_COPIA};\n\n"
        "export const VARIANTES = " + json.dumps(mapa, ensure_ascii=False, indent=2, sort_keys=True) + ";\n",
        encoding="utf-8")

    antes = sum((RAIZ / r).stat().st_size for r in mapa)
    despues = sum(copia_de(RAIZ / r).stat().st_size for r in mapa)
    print(f"{len(grandes)} imágenes grandes · {len(mapa)} con copia ({nuevas} nuevas)")
    print(f"Originales: {antes / 1048576:.1f} MB · copias: {despues / 1048576:.1f} MB")


if __name__ == "__main__":
    main()
