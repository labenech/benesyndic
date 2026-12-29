"""Création des PDF par Microsoft Edge ou Google Chrome, sans fenêtre."""

import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse

import base
import courriers
from metier import Erreur
from web import commun


def navigateur():
    """Edge est présent sur tout Windows récent ; Chrome convient aussi."""
    for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        for s in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            c = os.path.join(os.environ.get(v, "?"), s)
            if os.path.exists(c):
                return c
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    return shutil.which("google-chrome") or shutil.which("chromium") or (mac if os.path.exists(mac) else None)


def imprimer(pieces):
    """Enregistre en PDF chaque (fichier, document, paramètres)."""
    nav = navigateur()
    if not nav:
        raise Erreur("Microsoft Edge ou Google Chrome est nécessaire pour créer les PDF.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profil:
        for sortie, doc, q in pieces:
            nom = os.path.basename(sortie)
            try:
                if os.path.exists(sortie):
                    os.remove(sortie)
            except PermissionError:
                raise Erreur(f"Le fichier {nom} est ouvert dans un autre programme : fermez-le, puis recommencez.")
            url = f"http://127.0.0.1:{commun.PORT}/c/{base.copropriete()}/doc/{doc}?" + urllib.parse.urlencode(q)
            args = [
                nav,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                f"--user-data-dir={profil}",
                "--no-pdf-header-footer",
                f"--print-to-pdf={sortie}",
                url,
            ]
            if os.name != "nt":
                args.insert(1, "--no-sandbox")
            try:
                subprocess.run(args, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                pass
            # Sous Windows, Edge peut rendre la main avant d'avoir fini d'écrire le fichier.
            limite = time.monotonic() + 20
            while not courriers.complet(sortie) and time.monotonic() < limite:
                time.sleep(0.2)
            if not courriers.complet(sortie):
                raise Erreur(f"Le PDF {nom} n'a pas pu être créé.")
