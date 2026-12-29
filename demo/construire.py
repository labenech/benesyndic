"""Prépare le site de la démo : python demo/construire.py [dossier, « _site » par défaut]

Le site contient la page de la démo, l'application telle quelle dans un fichier compressé, et Pyodide (Python pour navigateur).
Pyodide est pris dans le dépôt npm, et son empreinte est vérifiée. Il est servi par le site lui-même : le visiteur ne contacte
aucun autre serveur.
"""

import base64
import hashlib
import io
import pathlib
import shutil
import sys
import tarfile
import urllib.request
import zipfile

# Pour changer de version : « npm view pyodide@VERSION dist.integrity » donne la nouvelle empreinte.
PYODIDE = "314.0.8"
EMPREINTE = "74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=="
UTILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")

ICI = pathlib.Path(__file__).resolve().parent
RACINE = ICI.parent


def application():
    """Fichier compressé : le dossier « app » et le pont, sans aucune donnée."""
    res = io.BytesIO()
    fichiers = [f for f in (RACINE / "app").rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    with zipfile.ZipFile(res, "w", zipfile.ZIP_DEFLATED) as z:
        for f in [*sorted(fichiers), ICI / "pont.py"]:
            z.write(f, f.relative_to(RACINE).as_posix())
    return res.getvalue()


def telecharger():
    """Archive de Pyodide, refusée si ce n'est pas exactement celle attendue."""
    adresse = f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz"
    with urllib.request.urlopen(adresse, timeout=120) as r:
        contenu = r.read()
    if base64.b64encode(hashlib.sha512(contenu).digest()).decode() != EMPREINTE:
        sys.exit("L'archive de Pyodide n'est pas celle attendue.")
    return contenu


def construire(site, pyodide):
    if site.exists():
        if any(site.iterdir()) and not (site / "relais.js").exists():
            sys.exit(f"Le dossier {site} contient autre chose qu'une démo : choisissez-en un autre.")
        shutil.rmtree(site)
    shutil.copytree(ICI / "page", site)
    accueil = site / "index.html"
    accueil.write_text(accueil.read_text(encoding="utf-8").replace("@PYODIDE@", PYODIDE), encoding="utf-8")
    (site / "application.zip").write_bytes(application())
    dossier = site / "pyodide" / PYODIDE
    dossier.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(pyodide)) as t:
        for nom in UTILES:
            (dossier / nom).write_bytes(t.extractfile(f"package/{nom}").read())


if __name__ == "__main__":
    cible = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "_site")
    construire(cible, telecharger())
    print(f"Démo prête dans {cible}. Pour l'essayer : python -m http.server -d {cible}, puis http://localhost:8000/")
