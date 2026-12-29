"""Petite copropriété fictive, commune à tous les tests, et serveurs locaux d'essai."""

import base64
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import zipfile

os.environ["SYNDIC_DONNEES"] = tempfile.mkdtemp(prefix="syndic_tests_")  # jamais les vraies données
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import base
import configuration
import creation
import metier as m
import releves
from comptabilite import outils
from web import catalogue, commun, requetes


class Copropriete(unittest.TestCase):
    """Trois lots, trois propriétaires. Chaque test part d'une base neuve, en mémoire."""

    def setUp(self):
        self.db = db = base.creer(":memory:")
        for n in ("512100", "601000", "601001", "616000", "701001", "105000", "472000", "400001", "451", "452", "453"):
            db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", (n, n))
        for j in ("BQ", "AC", "AP", "OD", "RP"):
            db.execute("INSERT INTO journal VALUES(?,?,NULL)", (j, j))
        db.execute("INSERT INTO cle(id,libelle) VALUES(1,'Général'),(199,'Eau')")
        for i in (1, 2, 3):
            db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES(?,?,?)", (str(i), f"C{i}", f"45{i}"))
            db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(?,?)", (i, str(i)))
            db.execute("INSERT INTO tantieme VALUES(?,1,?)", (i, 333))
        db.execute("INSERT INTO exercice VALUES(2030,'2030-01-01','2030-12-31',NULL)")
        for k in range(1, 13):
            db.execute("INSERT INTO echeance VALUES(2030,?,?)", (k, 50 if k in (1, 7) else 0))
        db.execute("INSERT INTO budget VALUES(2030,'616000',1,20000)")
        self.date, outils.horloge = outils.horloge, lambda: "2031-02-01"

    def tearDown(self):
        outils.horloge = self.date
        self.db.close()

    def _eau(self, db, annee, releves, **choix):
        m.enregistrer_eau(db, annee, releves, choix)
        return m.valider_eau(db, annee)

    def _exemple(self):
        """Copropriété fictive dans de vrais fichiers, avec un mot de passe à ne jamais laisser sortir. Renvoie la base et une fausse imprimante."""

        avant = base.DONNEES
        self.addCleanup(setattr, base, "DONNEES", avant)
        base.DONNEES = tempfile.mkdtemp(prefix="syndic_tests_")
        os.makedirs(os.path.join(base.dossier(), "factures", "2030"))
        outils.horloge = self.date
        creation.creer_exemple(base.fichier())
        db = base.ouvrir()
        self.addCleanup(db.close)
        piece = db.execute(
            "SELECT piece FROM ecriture WHERE compte LIKE '40%' AND credit>0 AND piece IS NOT NULL ORDER BY date DESC"
        ).fetchone()[0]
        with open(os.path.join(base.dossier(), "factures", "2030", "f.pdf"), "wb") as f:
            f.write(b"%PDF facture")
        db.execute("INSERT INTO facture(piece,nom,fichier,empreinte) VALUES(?,'f.pdf','2030/f.pdf','e')", (piece,))
        db.execute(
            "INSERT OR REPLACE INTO parametre VALUES('smtp_secret','MOTDEPASSESECRET'),('smtp_utilisateur','IDENTIFIANTSECRET'),('messagerie_propre','oui')"
        )
        db.execute(
            "INSERT INTO modification(groupe,le,tbl,ligne,avant,origine) VALUES(99,'2030','parametre',1,'{\"nom\":\"smtp_secret\",\"valeur\":\"MOTDEPASSESECRET\"}','utilitaires')"
        )
        with open(configuration.fichier(), "w", encoding="utf-8") as f:
            f.write(
                '{"messagerie":{"smtp_secret":"MOTDEPASSESECRET","smtp_utilisateur":"IDENTIFIANTSECRET"},"enveloppe":{"plis":"3"}}'
            )
        self.imprimes = []

        def imprimer(pieces):
            for sortie, doc, q in pieces:
                self.imprimes.append(doc)
                with open(sortie, "w", encoding="utf-8") as f:
                    f.write(catalogue.document(db, doc, q))

        return db, imprimer

    def _jusqu_au_bout(self, faire, db, d, imprimer):

        r = faire(db, d, catalogue.document, imprimer)
        while r["reste"]:
            r = faire(db, dict(travail=r["travail"]), catalogue.document, imprimer)
        return r

    def _sans_secret(self, dossier):
        """Cherche le mot de passe dans chaque fichier, y compris dans les fichiers compressés."""

        def voir(nom, octets):
            self.assertFalse(
                "tests/" not in nom and (b"MOTDEPASSESECRET" in octets or b"IDENTIFIANTSECRET" in octets), nom
            )
            if nom.endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(octets)) as z:
                    for n in z.namelist():
                        voir(n, z.read(n))

        for d, _, fs in os.walk(dossier):
            for f in fs:
                with open(os.path.join(d, f), "rb") as x:
                    voir(os.path.join(d, f), x.read())

    def _releve(self, compte, ops):

        ofx = (
            "<OFX><STMTRS><BANKTRANLIST>"
            + "".join(f"<STMTTRN><DTPOSTED>{j}<TRNAMT>{v}<NAME>{n}</STMTTRN>" for j, v, n in ops)
            + "</BANKTRANLIST></STMTRS></OFX>"
        )
        return releves.importer(self.db, compte, "x.ofx", contenu=base64.b64encode(ofx.encode()).decode())["id"]

    def _serveur(self, dossier):
        """Vrai serveur local sur un port libre. Renvoie la fonction d'appel et celle qui l'arrête."""
        import http.client

        avant = base.DONNEES, commun.PORT
        base.DONNEES = dossier
        s = requetes.Serveur(("127.0.0.1", 0), requetes.Requete)
        commun.PORT = s.server_address[1]
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def appel(chemin, d=None):
            c = http.client.HTTPConnection("127.0.0.1", commun.PORT, timeout=20)
            c.request(
                "GET" if d is None else "POST",
                chemin,
                None if d is None else json.dumps(d),
                {"Content-Type": "application/json"},
            )
            r = c.getresponse()
            corps = r.read()
            c.close()
            return r.status, json.loads(corps) if "json" in r.getheader("Content-Type") else corps.decode()

        def arreter():
            s.shutdown()
            s.server_close()
            base.DONNEES, commun.PORT = avant

        return appel, arreter

    def _faux_imap(self, dossiers, refuser=False):
        """Petit serveur IMAP local, le temps d'un test. Renvoie son port et ce qu'il a reçu."""
        import socketserver

        recu = []

        class Session(socketserver.StreamRequestHandler):
            def handle(self):
                dire = lambda t: self.wfile.write(t.encode() + b"\r\n")
                dire("* OK prêt".replace("ê", "e"))
                while ligne := self.rfile.readline():
                    tag, cmd, *reste = ligne.decode().strip().split(" ", 2)
                    cmd = cmd.upper()
                    if cmd == "CAPABILITY":
                        dire("* CAPABILITY IMAP4rev1")
                    elif cmd == "LOGIN" and refuser:
                        dire(f"{tag} NO refus")
                        continue
                    elif cmd == "LIST":
                        for d in dossiers:
                            dire("* LIST " + d)
                    elif cmd == "APPEND":
                        dire("+ ok")
                        recu.append((reste[0], self.rfile.read(int(re.search(r"\{(\d+)\}", reste[0])[1]))))
                        self.rfile.readline()
                    dire(f"{tag} OK fait")
                    if cmd == "LOGOUT":
                        return

        s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Session)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s.server_address[1], recu
