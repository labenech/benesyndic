"""Serveur local de l'application BénéSyndic. Écoute uniquement sur cet ordinateur."""

import json
import sys
import threading
import traceback
import urllib.request
import webbrowser

import base
from web.commun import PORT
from web.evolution import mettre_a_jour
from web.requetes import Requete, Serveur


def main():
    """Met les données à jour, ouvre le navigateur, puis attend les requêtes."""
    adresse = f"http://127.0.0.1:{PORT}/"
    ouvrir = "--sans-navigateur" not in sys.argv
    try:
        s = Serveur(("127.0.0.1", PORT), Requete)
    except OSError:
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                adresse + "api/ping", timeout=3
            ) as r:
                r = json.load(r)
                deja = r.get("application") == "syndic"
        except (OSError, ValueError):
            deja = False
        if not deja:
            sys.exit(f"Le port {PORT} est déjà utilisé par un autre programme.")
        if r["version"] != base.VERSION:
            sys.exit(
                f"BénéSyndic version {r['version']} est encore ouvert. Fermez son autre fenêtre noire, puis relancez la version {base.VERSION}."
            )
        print("L'application est déjà ouverte.")
        if ouvrir:
            webbrowser.open(adresse)
        return
    try:
        base.ranger()
    except base.RangementIncomplet as e:
        s.server_close()
        sys.exit(str(e))
    except Exception as e:  # base abîmée : elle reste où elle est, et le démarrage la signale
        traceback.print_exc()
        base.avis.append(
            f"Les données n'ont pas pu être rangées dans leur nouveau dossier ({e}). Elles sont restées à leur place."
        )
    for x in base.avis:
        print(x)
    for c in base.coproprietes():
        with base.dans(c["id"]):
            try:
                base.sauvegarder("demarrage")
                mettre_a_jour()
            except Exception as e:  # une base abîmée n'empêche pas d'ouvrir les autres copropriétés
                traceback.print_exc()
                print(f"{c['nom']} : données non mises à jour ({e}). Dossier : {base.dossier()}")
    print(
        f"BénéSyndic version {base.VERSION} est ouvert dans votre navigateur : {adresse}\nGardez cette fenêtre ouverte. Fermez-la pour quitter."
    )
    if ouvrir:
        threading.Timer(0.5, webbrowser.open, (adresse,)).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
