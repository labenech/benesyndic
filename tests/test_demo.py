"""Démo en ligne : l'application répond sans réseau, et ses adresses passent par le dossier de la démo."""

import json
import pathlib
import re
import sys
import tempfile
import unittest

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
from web import pdf

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "demo"))
import pont  # isort: skip

RACINE = "/benesyndic/s/abc"


class TestDemo(Copropriete):
    def setUp(self):
        super().setUp()
        avant = base.DONNEES, pdf.imprimer
        dossier = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

        def remettre():
            base.DONNEES, pdf.imprimer = avant
            dossier.cleanup()

        self.addCleanup(remettre)
        base.DONNEES = dossier.name
        pont.demarrer()

    def lire(self, chemin):
        return pont.repondre("GET", chemin, b"", RACINE)

    def envoyer(self, nom, d):
        code, _, contenu = pont.repondre("POST", f"/c/1/api/{nom}", json.dumps(d).encode(), RACINE)
        return code, json.loads(contenu)

    def test_adresses(self):
        """Aucune adresse de l'application ne sort du dossier de la démo."""
        statique = pathlib.Path(base.RACINE, "app", "static")
        trouvees = 0
        for f in [statique / "index.html", *(statique / "js").rglob("*.js")]:
            code, _, contenu = self.lire(f"/static/{f.relative_to(statique).as_posix()}")
            self.assertEqual(code, 200)
            for ligne in contenu.decode().splitlines():
                if not ligne.lstrip().startswith("//"):
                    self.assertNotRegex(ligne, r"""["'`]/(c|static|api|doc)/|href ?= ?["'`]/["'`]""", f.name)
            trouvees += contenu.count(RACINE.encode())
        self.assertGreater(trouvees, 10)
        serveur = self.lire("/static/js/outils/serveur.js")[2].decode()
        ancre = re.search(r"pathname\.match\(/(.*)/\)", serveur)[1].replace(r"\/", "/")
        self.assertEqual(re.search(ancre, f"{RACINE}/c/12/")[1], "12")
        self.assertIn(f': "{RACINE}"', serveur)
        self.assertIn('split("/")', self.lire("/static/js/outils/navigation.js")[2].decode())

    def test_lecture_et_saisie(self):
        code, _, contenu = self.lire("/c/1/api/etat?")
        etat = json.loads(contenu)
        self.assertEqual((code, etat["parametres"]["immeuble"]), (200, "Résidence des Tilleuls"))
        code, r = self.envoyer("sauvegarder", {})
        self.assertEqual(code, 200, r)
        code, entetes, contenu = self.lire("/c/1/doc/tantiemes?")
        self.assertEqual(code, 200)
        self.assertIn("frame-ancestors 'self'", entetes["Content-Security-Policy"])
        self.assertIn(f'"{RACINE}/static/document.css"', contenu.decode())

    def test_courriers(self):
        """Les courriers sont des pages à imprimer, à la place des PDF."""
        with base.connexion() as db:
            appel = db.execute("SELECT id FROM appel").fetchone()[0]
        d = dict(genre="appel", id=appel)
        code, r = self.envoyer("courriers_creer", d)
        self.assertEqual((code, r.get("reste")), (200, 0), r)
        self.assertTrue(self.envoyer("courriers_etat", d)[1]["complet"])
        code, entetes, contenu = self.lire(f"/c/1/courrier.pdf?genre=appel&id={appel}")
        self.assertEqual((code, entetes["Content-Type"]), (200, "text/html; charset=utf-8"))
        self.assertIn("MARTIN Claire", contenu.decode())

    def test_refus(self):
        for nom in pont.INDISPONIBLES:
            self.assertEqual(self.envoyer(nom, {})[0], 400)
        for nom in ("smtp_mot", "imap_serveur"):
            self.assertEqual(self.envoyer("parametres", dict(valeurs={nom: "x"})), (400, dict(erreur=pont.MESSAGERIE)))
        self.assertEqual(self.envoyer("parametres", dict(valeurs=dict(ville="AILLEURS")))[0], 200)


if __name__ == "__main__":
    unittest.main()
