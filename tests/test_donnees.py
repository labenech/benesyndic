"""Fichiers de données, réglages, copropriétés multiples, sauvegardes et utilitaires."""

import base64
import os
import pathlib
import re
import sqlite3
import tempfile
import threading

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import annexes
import avances
import base
import configuration
import creation
import documents
import factures
import metier as m
import modifications
import releves
import restauration
import utilitaires
from comptabilite import outils
from web import commun, evolution, lectures, requetes


class TestDonnees(Copropriete):
    def test_exemple(self):
        """La copropriété fictive est équilibrée et tous ses documents s'éditent."""

        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "x.sqlite")
            outils.horloge = self.date
            creation.creer_exemple(chemin)
            db = base.ouvrir(chemin)
            self.assertEqual(db.execute("SELECT sum(debit-credit) FROM ecriture").fetchone()[0], 0)
            a = db.execute("SELECT annee FROM exercice").fetchone()[0]
            for html in (
                documents.appel(db, 1),
                documents.gabarit(db),
                documents.depenses(db, a),
                documents.tantiemes(db),
                documents.budget(db, a),
                documents.repartition(db, a),
                *(annexes.annexe(db, n, a) for n in range(1, 6)),
            ):
                self.assertIn("</html>", html)
            db.close()

    def test_ranger_les_donnees(self):
        """La première copropriété passe dans son dossier : reprise après une interruption, retour en cas de blocage, jamais deux bases."""

        avant, vrai = base.DONNEES, os.rename
        lire = lambda *c: pathlib.Path(base.DONNEES, *c).read_text()

        def preparer():
            base.DONNEES = tempfile.mkdtemp()
            for c in (
                "factures/2030/a.pdf",
                "documents/b.pdf",
                "sauvegardes/ancienne.sqlite",
                "complements.json",
                "configuration.json",
                "coproprietes/2/temoin",
            ):
                p = pathlib.Path(base.DONNEES, *c.split("/"))
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(c if c.endswith(("pdf", "sqlite")) else "{}")
            db = base.creer(os.path.join(base.DONNEES, "syndic.sqlite"))
            db.execute("INSERT INTO parametre VALUES('immeuble','Alpha')")
            db.close()

        def verifier():
            self.assertEqual(sorted(os.listdir(base.DONNEES)), ["configuration.json", "coproprietes"])
            self.assertEqual(
                (
                    lire("coproprietes", "1", "factures", "2030", "a.pdf"),
                    lire("coproprietes", "1", "sauvegardes", "ancienne.sqlite"),
                ),
                ("factures/2030/a.pdf", "sauvegardes/ancienne.sqlite"),
            )
            self.assertEqual([c["nom"] for c in base.coproprietes()], ["Alpha"])
            self.assertTrue(any("avant-rangement" in n for n in os.listdir(base.sauvegardes())))

        try:
            preparer()
            self.assertEqual(base.dossier(), base.DONNEES)
            base.ranger()
            verifier()
            self.assertEqual(len(base.avis), 1)
            base.ranger()
            self.assertEqual(base.avis, [])
            # Coupure après chaque déplacement possible : l'ancienne base reste active, puis le rangement reprend.
            for etape in range(1, 5):
                preparer()
                compte = [0]

                def coupe(a, b):
                    compte[0] += 1
                    if compte[0] > etape:
                        raise KeyboardInterrupt
                    vrai(a, b)

                base.os.rename = coupe
                self.assertRaises(KeyboardInterrupt, base.ranger)
                base.os.rename = vrai
                self.assertEqual((base.dossier(), [c["nom"] for c in base.coproprietes()]), (base.DONNEES, ["Alpha"]))
                base.ranger()
                verifier()
            # Base bloquée par un autre programme : tout revient à sa place.
            preparer()
            contenu = lambda: sorted(
                str(p.relative_to(base.DONNEES))
                for p in pathlib.Path(base.DONNEES).rglob("*")
                if p.is_file() and "avant-rangement" not in p.name
            )
            noms = contenu()

            def bloque(a, b):
                if a.endswith(os.path.join(base.DONNEES, "syndic.sqlite")):
                    raise PermissionError("bloqué")
                vrai(a, b)

            base.os.rename = bloque
            base.ranger()
            base.os.rename = vrai
            self.assertEqual((contenu(), base.dossier(), len(base.avis)), (noms, base.DONNEES, 1))
            base.ranger()
            verifier()
            # Ancienne version relancée après coup : la base rangée reste la seule utilisée, l'autre n'est pas touchée.
            base.creer(os.path.join(base.DONNEES, "syndic.sqlite")).close()
            base.ranger()
            self.assertEqual((base.coproprietes()[0]["nom"], len(base.avis)), ("Alpha", 1))
            self.assertTrue(os.path.isfile(os.path.join(base.DONNEES, "syndic.sqlite")))
            # Nouveau fichier de compléments déjà en place : l'ancien est gardé à côté.
            preparer()
            os.makedirs(os.path.join(base.DONNEES, "coproprietes", "1"))
            with open(os.path.join(base.DONNEES, "coproprietes", "1", "complements.json"), "w") as f:
                f.write("neuf")
            base.ranger()
            self.assertEqual(
                (lire("coproprietes", "1", "complements.json"), lire("coproprietes", "1", "complements-ancien.json")),
                ("neuf", "{}"),
            )
        finally:
            base.os.rename = vrai
            base.DONNEES = avant
            base.avis.clear()

    def test_utilitaires(self):

        avant, dossier = base.DONNEES, tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.addCleanup(setattr, base, "DONNEES", avant)
        base.DONNEES = dossier.name
        os.makedirs(base.dossier())
        db = base.ouvrir()
        self.addCleanup(db.close)
        self.db.backup(db)
        lancer = lambda **d: utilitaires.modifier(d, lectures.verifier_lecture)
        p = m.virement(db, "2030-02-01", "OD", "Test", "512100", "451", 1250)
        e = dict(db.execute("SELECT rowid _l, * FROM ecriture WHERE piece=? AND debit>0", (p,)).fetchone())
        noms = {t["nom"] for t in utilitaires.liste(db)}
        self.assertEqual(noms, {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")})
        self.assertTrue(all(t["rubrique"] != "Autres" for t in utilitaires.liste(db)))  # chacune est expliquée
        chercher = lambda t: [l["id"] for l in utilitaires.lire(db, "ecriture", t)["lignes"]]
        self.assertEqual((len(chercher("12,50")), len(chercher("01/02/2030")), chercher("%")), (2, 2, []))
        self.assertIn(";12,50;0,00;", utilitaires.exporter(db, "ecriture"))
        self.assertRaises(m.Erreur, utilitaires.lire, db, "ecriture; DROP TABLE lot")
        self.assertRaises(m.Erreur, utilitaires.lire, db, "ecriture", "", "1; x")
        # Sans confirmation, rien ne change : on voit seulement ce que cela donnerait.
        d = dict(table="ecriture", action="modifier", ligne=e["_l"], valeurs=dict(debit=1300))
        r = lancer(**d)
        self.assertEqual(
            (
                len(r["creees"]),
                r["clos"],
                db.execute("SELECT debit FROM ecriture WHERE id=?", (e["id"],)).fetchone()[0],
            ),
            (1, [], 1250),
        )
        self.assertIn("pas équilibrée", r["creees"][0])
        self.assertRaises(m.Erreur, lancer, **d | dict(attendu=dict(debit=9)))  # changé entre-temps
        r = lancer(**d | dict(confirme=True))
        self.assertTrue(os.path.exists(os.path.join(base.sauvegardes(), r["copie"])))
        self.assertEqual(
            (
                db.execute("SELECT debit FROM ecriture WHERE id=?", (e["id"],)).fetchone()[0],
                len(utilitaires.anomalies(db)),
            ),
            (1300, 1),
        )
        g = modifications.historique(db)[0]["groupe"]
        self.assertEqual(len(utilitaires.annuler(dict(groupe=g), lectures.verifier_lecture)["resolues"]), 1)
        utilitaires.annuler(dict(groupe=g, confirme=True), lectures.verifier_lecture)
        self.assertEqual(
            (db.execute("SELECT debit FROM ecriture WHERE id=?", (e["id"],)).fetchone()[0], utilitaires.anomalies(db)),
            (1250, {}),
        )
        # Supprimer puis remettre, y compris dans une table sans numéro propre ; un changement ultérieur bloque l'annulation.
        t = db.execute("SELECT rowid, * FROM tantieme LIMIT 1").fetchone()
        lancer(table="tantieme", action="supprimer", ligne=t["rowid"], confirme=True)
        utilitaires.annuler(
            dict(groupe=modifications.historique(db)[0]["groupe"], confirme=True), lectures.verifier_lecture
        )
        self.assertEqual(
            tuple(db.execute("SELECT rowid, * FROM tantieme WHERE rowid=?", (t["rowid"],)).fetchone()), tuple(t)
        )
        lancer(table="cle", action="ajouter", valeurs=dict(id="", libelle="Essai"), confirme=True)
        n = db.execute("SELECT id FROM cle WHERE libelle='Essai'").fetchone()[0]
        lancer(table="cle", action="modifier", ligne=n, valeurs=dict(id=str(n + 5)), confirme=True)
        h = modifications.historique(db)
        self.assertRaises(
            m.Erreur, utilitaires.annuler, dict(groupe=h[1]["groupe"], confirme=True), lectures.verifier_lecture
        )
        for x in h[:2]:
            utilitaires.annuler(dict(groupe=x["groupe"], confirme=True), lectures.verifier_lecture)
        self.assertEqual(db.execute("SELECT count(*) FROM cle WHERE libelle='Essai'").fetchone()[0], 0)
        # Un lien rompu avertit ; une base illisible, une valeur impossible ou une table protégée sont refusées.
        self.assertTrue(
            lancer(
                table="compte",
                action="supprimer",
                ligne=db.execute("SELECT rowid FROM compte WHERE numero='451'").fetchone()[0],
            )["creees"]
        )
        for x in (
            dict(table="exercice", action="modifier", ligne=2030, valeurs=dict(fin="")),
            dict(table="ecriture", action="modifier", ligne=e["_l"], valeurs=dict(cle="abc")),
            dict(table="ecriture", action="modifier", ligne=e["_l"], valeurs=dict(date="2030-02-31")),
            dict(table="modification", action="supprimer", ligne=1),
            dict(table="coproprietaire", action="modifier", ligne=1, valeurs=dict(intitule="x")),
        ):
            self.assertRaises(m.Erreur, lancer, **x, confirme=True)
        # Exercice clôturé : possible, mais annoncé.
        db.execute("UPDATE exercice SET cloture_le='2031-05-01' WHERE annee=2030")
        r = lancer(table="ecriture", action="modifier", ligne=e["_l"], valeurs=dict(libelle="Corrigé"))
        self.assertEqual((r["clos"], r["creees"]), ([2030], []))
        # Un mot de passe n'est ni montré, ni trouvé, ni modifiable.
        db.execute("INSERT INTO parametre VALUES('smtp_secret','abcdef')")
        i = db.execute("SELECT rowid FROM parametre WHERE nom='smtp_secret'").fetchone()[0]
        self.assertNotIn("abcdef", str(utilitaires.lire(db, "parametre")) + utilitaires.exporter(db, "parametre"))
        self.assertEqual(utilitaires.lire(db, "parametre", "abcdef")["total"], 0)
        self.assertRaises(m.Erreur, lancer, table="parametre", action="modifier", ligne=i, valeurs=dict(valeur="x"))

    def test_utilitaires_contrepartie(self):

        avant = base.DONNEES
        self.addCleanup(setattr, base, "DONNEES", avant)
        base.DONNEES = tempfile.mkdtemp(prefix="syndic_tests_")
        os.makedirs(base.dossier())
        db = base.ouvrir()
        self.addCleanup(db.close)
        self.db.execute("INSERT INTO compte(numero,libelle) VALUES('103100','Avances')")
        self.db.backup(db)
        lancer = lambda ligne, action="modifier", **d: utilitaires.modifier(
            dict(table="ecriture", ligne=ligne, action=action, contrepartie=True, confirme=True) | d,
            lectures.verifier_lecture,
        )
        defaire = lambda: utilitaires.annuler(
            dict(groupe=modifications.historique(db)[0]["groupe"], confirme=True), lectures.verifier_lecture
        )
        lire = lambda *ids: [
            tuple(
                db.execute(
                    "SELECT date,libelle,compte,contrepartie,debit,credit FROM ecriture WHERE id=?", (i,)
                ).fetchone()
                or ()
            )
            for i in ids
        ]
        p = m.virement(db, "2030-02-01", "BQ", "Règlement", "512100", "451", 1250)
        a, b = (r[0] for r in db.execute("SELECT id FROM ecriture WHERE piece=? ORDER BY debit DESC", (p,)))
        origine = lire(a, b)
        # Montant du côté opposé, date et libellé identiques, compte reporté dans la colonne « contrepartie ».
        copies = len(os.listdir(base.sauvegardes())) if os.path.isdir(base.sauvegardes()) else 0
        r = lancer(a, valeurs=dict(date="2030-03-01", libelle="Corrigé", debit=1300, compte="472000"))
        self.assertEqual((r["creees"], r["contrepartie"]["suivie"]), ([], True))
        self.assertEqual(
            lire(a, b),
            [("2030-03-01", "Corrigé", "472000", "451", 1300, 0), ("2030-03-01", "Corrigé", "451", "472000", 0, 1300)],
        )
        self.assertEqual(
            (len(os.listdir(base.sauvegardes())) - copies, len(modifications.historique(db)[0]["lignes"])), (1, 2)
        )
        defaire()
        self.assertEqual(lire(a, b), origine)
        # « Cette ligne seulement » : la contrepartie est montrée, mais pas changée.
        r = lancer(a, valeurs=dict(debit=1300), contrepartie=False, confirme=False)
        self.assertEqual(
            (len(r["contrepartie"]["lignes"]), r["contrepartie"]["suivie"], len(r["creees"])), (1, False, 1)
        )
        # Rapprochée avec la banque : signalé, et le lien part et revient avec la pièce.

        ofx = "<OFX><STMTRS><BANKTRANLIST><STMTTRN><DTPOSTED>20300201<TRNAMT>12.50<NAME>X</STMTTRN></BANKTRANLIST></STMTRS></OFX>"
        releves.importer(db, "512100", "x.ofx", contenu=base64.b64encode(ofx.encode()).decode())
        releves.valider(db, [db.execute("SELECT id FROM releve_ligne").fetchone()[0]], [a])
        self.assertIn("rapprochée", str(lancer(b, valeurs=dict(credit=1300), confirme=False)["contrepartie"]["notes"]))
        r = lancer(b, "supprimer")
        self.assertEqual(
            (lire(a, b), db.execute("SELECT count(*) FROM releve_lien").fetchone()[0], r["creees"]), ([(), ()], 0, [])
        )
        defaire()
        self.assertEqual((lire(a, b), db.execute("SELECT count(*) FROM releve_lien").fetchone()[0]), (origine, 1))
        # Appel de fonds : la suppression porte sur toute la pièce, un montant n'est pas réparti.
        n = m.valider_appel(db, "2030-06-01", "autre", "Avance", "103100", [dict(cle=1, montant=3000)])
        p = db.execute("SELECT piece FROM appel WHERE id=?", (n,)).fetchone()[0]
        ids = [r[0] for r in db.execute("SELECT id FROM ecriture WHERE piece=?", (p,))]
        self.assertGreater(len(ids), 2)
        r = lancer(ids[0], valeurs=dict(debit=1), confirme=False)
        self.assertIn("pas réparti", str(r["contrepartie"]["notes"]))
        self.assertEqual(r["contrepartie"]["lignes"], [])
        photo = lambda: [
            [tuple(x) for x in db.execute(f"SELECT * FROM {t} ORDER BY rowid")]
            for t in ("ecriture", "appel", "appel_ligne", "avance_lot")
        ]
        plein = photo()
        self.assertEqual(lancer(ids[0], "supprimer")["creees"], [])
        self.assertEqual(
            db.execute(
                "SELECT (SELECT count(*) FROM ecriture WHERE piece=?)+(SELECT count(*) FROM appel)+(SELECT count(*) FROM appel_ligne)",
                (p,),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(avances.etat(db, "2030-12-31")["ecart"], 0)
        defaire()
        self.assertEqual(photo(), plein)
        # Sans numéro de pièce : retrouvée si elle est seule possible, jamais devinée sinon.
        sans = lambda c, k, d, cr: db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,contrepartie,debit,credit) VALUES('2030-05-05','RP','Repris',?,?,?,?)",
            (c, k, d, cr),
        ).lastrowid
        x, y = sans("616000", "400001", 900, 0), sans("400001", "616000", 0, 900)
        lancer(x, valeurs=dict(date="2030-05-06"))
        self.assertEqual([l[0] for l in lire(x, y)], ["2030-05-06"] * 2)
        defaire()
        z = sans("400001", "616000", 0, 900)
        for i in (x, y, z):
            r = lancer(i, "supprimer", confirme=False)["contrepartie"]
            self.assertEqual((r["lignes"], "plusieurs lignes" in r["notes"][0]), ([], True))

    def test_documentation_de_la_base(self):
        """Chaque table et chaque colonne est décrite, et les requêtes données en exemple fonctionnent."""

        with open(os.path.join(base.RACINE, "docs", "base-de-donnees.md"), encoding="utf-8") as f:
            doc = f.read()
        decrit = {
            t: {
                c
                for l in corps.split("\n## ")[0].splitlines()
                if l.startswith("|")
                for c in re.findall(r"`(\w+)`", l.split("|")[1])
            }
            for t, corps in re.findall(r"\n### `(\w+)`\n(.*?)(?=\n### |\Z)", doc, re.S)
        }
        reel = {
            t: {r["name"] for r in self.db.execute(f"PRAGMA table_xinfo({t})")}
            for (t,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        reel["parametre"] = decrit["parametre"]  # la page liste aussi les noms des réglages
        self.assertEqual(decrit, reel)
        for sql in re.findall(r"```sql\n(.*?)```", doc, re.S):
            self.db.execute(sql).fetchall()

    def test_reglages_du_logiciel(self):
        """La messagerie et l'enveloppe sont dans configuration.json, communes sauf choix contraire, et rien ne se perd à la mise à jour."""

        with tempfile.TemporaryDirectory() as d:
            avant, base.DONNEES = base.DONNEES, d
            try:
                un, deux = base.creer(":memory:"), base.creer(":memory:")
                self.addCleanup(un.close)
                self.addCleanup(deux.close)
                un.execute("INSERT INTO parametre VALUES('smtp_serveur','un.invalid'),('plis','2'),('iban','FR1')")
                deux.execute("INSERT INTO parametre VALUES('smtp_serveur','deux.invalid'),('plis','2')")
                for db in (un, deux, un, deux):  # une seconde fois ne change rien
                    configuration.deplacer(db)
                self.assertEqual(
                    configuration.lire(), {"messagerie": {"smtp_serveur": "un.invalid"}, "enveloppe": {"plis": "2"}}
                )
                self.assertEqual(
                    [tuple(x) for x in un.execute("SELECT * FROM parametre WHERE nom<>'courriers_depuis'")],
                    [("iban", "FR1")],
                )
                lu = lambda db, k: documents.params(db).get(k)
                self.assertEqual([lu(x, "smtp_serveur") for x in (un, deux)], ["un.invalid", "deux.invalid"])
                configuration.enregistrer(un, "enveloppe", {"plis": "3"})
                self.assertEqual([lu(x, "plis") for x in (un, deux)], ["3", "3"])
                configuration.enregistrer(deux, "enveloppe", {"adresse_haut": "60"}, propre=True)
                self.assertEqual(
                    [(lu(x, "plis"), lu(x, "adresse_haut")) for x in (un, deux)], [("3", None), ("3", "60")]
                )
                configuration.enregistrer(
                    deux, "messagerie", {"smtp_serveur": "ignoré"}
                )  # retour aux réglages communs, tels quels
                self.assertEqual([lu(x, "smtp_serveur") for x in (un, deux)], ["un.invalid", "un.invalid"])
                # Une ancienne sauvegarde rechargée ne change pas les réglages actuels.
                un.execute("INSERT INTO parametre VALUES('smtp_serveur','vieux.invalid')")
                configuration.deplacer(un, restauration=True)
                self.assertEqual([lu(x, "smtp_serveur") for x in (un, deux)], ["un.invalid", "un.invalid"])
                with open(configuration.fichier(), "w") as f:
                    f.write("{abîmé")
                self.assertEqual((configuration.lire(), lu(un, "iban")), ({}, "FR1"))
            finally:
                base.DONNEES = avant

    def test_reprise_de_l_ancien_syndic(self):
        """Des soldes repris sans contrepartie sont normaux ; une autre écriture seule reste à regarder."""
        db = self.db
        db.execute("INSERT INTO journal VALUES('AN','A nouveau',NULL)")
        db.execute("INSERT INTO exercice VALUES(2029,'2029-01-01','2029-12-31',NULL)")
        seule = lambda date, journal, compte, montant: db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit) VALUES(?,?,'x',?,?)",
            (date, journal, compte, montant),
        )
        seule("2029-12-31", "AN", "451", 7000)
        m.virement(db, "2029-05-01", "AC", "Eau", "601000", "400001", 5000, 1)
        db.execute("UPDATE exercice SET cloture_le='2029-12-31' WHERE annee=2029")
        c = m.controler(db, 2029)
        self.assertEqual(
            (c["ecart"], c["a_expliquer"], [p.get("normal") for p in c["points"]]), (7000, 0, [True, True])
        )
        seule("2030-04-01", "RP", "472000", 5001)  # arrondi où l'ancien logiciel a compté les charges reprises
        c = m.controler(db, 2030)
        self.assertEqual((c["ecart"], c["a_expliquer"], [p.get("normal") for p in c["points"]]), (5001, 0, [True]))
        seule("2030-04-01", "OD", "472000", 900)
        c = m.controler(db, 2030)
        self.assertEqual(
            (c["a_expliquer"], [e["montant"] for p in c["points"] if not p.get("normal") for e in p["ecritures"]]),
            (900, [900]),
        )

    def test_demandes_du_navigateur(self):
        """Une icône demandée par le navigateur est « introuvable », et une connexion coupée n'affiche pas d'erreur."""
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            appel, arreter = self._serveur(d)
            try:
                for chemin in ("/favicon.ico", "/.well-known/appspecific/x.json"):
                    self.assertEqual(appel(chemin), (404, dict(erreur="Introuvable.")))
                self.assertIn("rechargez la page", appel("/api/ancienne")[1]["erreur"])
            finally:
                arreter()
        r = object.__new__(requetes.Requete)
        r.wfile = mock.Mock(**{"write.side_effect": ConnectionAbortedError})
        r.request_version, r.requestline, r.headers = "HTTP/1.1", "", {"Host": f"127.0.0.1:{commun.PORT}"}
        r.executer(lambda: r.copropriete("/api/ancienne"))
        self.assertTrue(r.close_connection)

    def test_envoi_trop_volumineux(self):
        """Un envoi au-delà de la limite est refusé avec un message, sans être gardé en mémoire ni bloquer le serveur."""
        with tempfile.TemporaryDirectory() as d:
            appel, arreter = self._serveur(d)
            avant = requetes.LIMITE
            requetes.LIMITE = 2 << 20
            try:
                code, r = appel("/api/essai", dict(x="a" * (3 << 20)))
                self.assertEqual((code, r["erreur"]), (400, "Envoi trop volumineux : la limite est de 2 Mo."))
                self.assertEqual(appel("/api/ping")[0], 200)
            finally:
                requetes.LIMITE = avant
                arreter()

    def test_plusieurs_coproprietes(self):

        outils.horloge = self.date
        fiche = lambda nom: dict(immeuble=nom, debut=self.date()[:4] + "-01-01", mois=[1])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            appel, arreter = self._serveur(d)
            try:
                self.assertEqual(appel("/api/ping")[1]["coproprietes"], [])
                self.assertEqual(appel("/c/1/api/etat")[0], 400)
                self.assertEqual(appel("/c/nouvelle/api/creer", fiche("Alpha"))[1]["copropriete"], "1")
                self.assertTrue(os.path.isfile(os.path.join(d, "coproprietes", "1", "syndic.sqlite")))
                self.assertEqual(appel("/c/nouvelle/api/creer", fiche("Beta") | dict(debut="faux"))[0], 400)
                self.assertFalse(os.path.exists(os.path.join(d, "coproprietes", "2")))
                self.assertEqual(appel("/c/nouvelle/api/creer", fiche("Beta"))[1]["copropriete"], "2")
                self.assertEqual(
                    [(c["id"], c["nom"]) for c in appel("/api/ping")[1]["coproprietes"]],
                    [("1", "Alpha"), ("2", "Beta")],
                )
                # Des enregistrements simultanés vont chacun dans leur copropriété.
                noms = {i: [f"{'AB'[i - 1]}{n}" for n in range(12)] for i in (1, 2)}
                fils = [
                    threading.Thread(
                        target=lambda i=i, n=n: appel(
                            f"/c/{i}/api/fiche", dict(table="fournisseur", id=None, valeurs=dict(nom=n))
                        )
                    )
                    for n1 in range(12)
                    for i in (1, 2)
                    for n in [noms[i][n1]]
                ]
                for f in fils:
                    f.start()
                for f in fils:
                    f.join()
                for i in (1, 2):
                    e = appel(f"/c/{i}/api/etat")[1]
                    self.assertEqual(
                        (e["copropriete"], sorted(f["nom"] for f in e["fournisseurs"])), (str(i), sorted(noms[i]))
                    )
                self.assertIn("Beta", appel("/c/2/doc/gabarit")[1])
                self.assertNotIn("Alpha", appel("/c/2/doc/gabarit")[1])
                # Sans copropriété dans l'adresse, ou avec un numéro inconnu, rien n'est lu ni enregistré.
                for chemin in ("/api/etat", "/c/3/api/etat", "/c/0/api/etat", "/c/../api/etat"):
                    self.assertEqual(appel(chemin)[0], 400)
                self.assertEqual(appel("/api/fiche", dict(table="fournisseur", id=None, valeurs=dict(nom="X")))[0], 400)
                # Un exemple effacé ne laisse que ses sauvegardes, et son numéro ne resert pas.
                self.assertEqual(appel("/c/nouvelle/api/essai", {})[1]["copropriete"], "3")
                self.assertEqual(appel("/c/2/api/quitter_essai", {})[0], 400)
                self.assertEqual(appel("/c/3/api/quitter_essai", {})[0], 200)
                self.assertEqual(len(appel("/api/ping")[1]["coproprietes"]), 2)
                self.assertEqual(appel("/c/nouvelle/api/essai", {})[1]["copropriete"], "4")
                # Un même dossier d'extranet ne peut pas servir à deux copropriétés.
                drive = os.path.join(d + "_drive", "E")
                os.makedirs(drive)
                self.assertEqual(appel("/c/1/api/extranet_reglages", dict(dossier=drive, depuis=2030))[0], 200)
                self.assertEqual(appel("/c/2/api/extranet_reglages", dict(dossier=drive, depuis=2030))[0], 400)
                self.assertEqual(
                    appel("/c/2/api/extranet_reglages", dict(dossier=os.path.join(drive, "x"), depuis=2030))[0], 400
                )
                os.rmdir(drive)
                os.rmdir(d + "_drive")
            finally:
                arreter()

    def test_recharger_une_sauvegarde(self):

        outils.horloge = self.date
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            appel, arreter = self._serveur(d)
            try:
                appel("/c/nouvelle/api/essai", {})
                nom = appel("/c/1/api/sauvegarder", {})[1]["nom"]
                nombre = appel("/c/1/api/etat")[1]["ecritures"]
                ajouter = lambda: appel(
                    "/c/1/api/operation",
                    dict(genre="od", date=self.date(), libelle="Après", debit="512100", credit="471000", montant=100),
                )
                self.assertEqual(ajouter()[0], 200)
                appel("/c/1/api/parametres", dict(valeurs=dict(extranet_choix="{}")))
                r = appel("/c/1/api/apercu_sauvegarde", dict(nom=nom))[1]
                self.assertEqual(
                    (r["sauvegarde"]["ecritures"], r["actuel"]["ecritures"], r["alertes"]), (nombre, nombre + 2, [])
                )
                self.assertEqual(appel("/c/1/api/etat")[1]["ecritures"], nombre + 2)  # l'aperçu ne change rien
                copie = appel("/c/1/api/restaurer", dict(nom=nom))[1]["copie"]
                e = appel("/c/1/api/etat")[1]
                self.assertEqual((e["ecritures"], e["parametres"]["extranet_choix"]), (nombre, "{}"))
                appel("/c/1/api/restaurer", dict(nom=copie))  # et l'on peut revenir en avant
                self.assertEqual(appel("/c/1/api/etat")[1]["ecritures"], nombre + 2)
                # Fichiers refusés : les données restent intactes.
                base64_de = lambda o: base64.b64encode(o).decode()
                autre = os.path.join(d, "autre.sqlite")
                x = sqlite3.connect(autre)
                x.execute("CREATE TABLE a(b)")
                x.commit()
                x.close()
                octets = pathlib.Path(d, "coproprietes", "1", "sauvegardes", nom).read_bytes()
                futur = os.path.join(d, "futur.sqlite")
                with open(futur, "wb") as f:
                    f.write(octets)
                x = sqlite3.connect(futur)
                x.execute("PRAGMA user_version=9999")
                x.close()
                lire = lambda c: pathlib.Path(c).read_bytes()
                for mauvais in (
                    dict(nom="../syndic.sqlite"),
                    dict(nom=""),
                    dict(contenu=base64_de(b"%PDF")),
                    dict(contenu="é"),
                    dict(contenu=base64_de(lire(autre))),
                    dict(contenu=base64_de(lire(futur))),
                    dict(contenu=base64_de(octets[:9000])),
                ):
                    self.assertEqual(appel("/c/1/api/restaurer", mauvais)[0], 400, mauvais.get("nom"))
                self.assertEqual(appel("/c/1/api/etat")[1]["ecritures"], nombre + 2)
                # Sauvegarde d'une version ancienne ou d'une autre copropriété.
                vieille = os.path.join(d, "vieille.sqlite")
                x = sqlite3.connect(vieille)
                x.executescript(base.SCHEMA)
                x.execute("INSERT INTO exercice VALUES(2020,'2020-01-01','2020-12-31',NULL)")
                x.execute("INSERT INTO parametre VALUES('immeuble','Vieille')")
                x.commit()
                x.close()
                contenu = base64_de(lire(vieille))
                r = appel("/c/1/api/apercu_sauvegarde", dict(contenu=contenu))[1]
                self.assertTrue(r["sauvegarde"]["immeuble"] == "Vieille" and "autre copropriété" in r["alertes"][0])
                self.assertEqual(appel("/c/nouvelle/api/restaurer", dict(contenu=contenu))[1]["copropriete"], "2")
                self.assertEqual(appel("/c/2/api/etat")[1]["parametres"]["immeuble"], "Vieille")
            finally:
                arreter()

    def test_deux_copies_dans_la_meme_seconde(self):
        """Chaque copie garde son contenu, et les deux figurent dans la liste."""
        db, _ = self._exemple()
        noms = []
        for i in range(3):
            db.execute("INSERT OR REPLACE INTO parametre VALUES('essai_copie',?)", (str(i),))
            noms.append(base.sauvegarder("avant-utilitaires"))
        self.assertEqual(len(set(noms)), 3)
        self.assertLessEqual(set(noms), {x["nom"] for x in restauration.liste()})
        for i, nom in enumerate(noms):
            x = sqlite3.connect(os.path.join(base.sauvegardes(), nom))
            self.assertEqual(x.execute("SELECT valeur FROM parametre WHERE nom='essai_copie'").fetchone(), (str(i),))
            x.close()

    def test_sauvegarde_truquee(self):
        """Un nom de fichier qui sort de ses dossiers n'est ni ouvert, ni copié."""
        db, _ = self._exemple()
        self.assertIsNotNone(factures.emplacement("2030/f.pdf"))
        dehors = os.path.join(base.DONNEES, "secret.pdf")
        pathlib.Path(dehors).write_text("%PDF hors du dossier", encoding="utf-8")
        relatif = os.path.relpath(dehors, os.path.join(base.dossier(), "factures"))
        for faux in (relatif, relatif.replace(os.sep, "/"), dehors, dehors.replace(os.sep, "/"), "..", "", "2030/"):
            with self.subTest(faux=faux):
                self.assertIsNone(factures.emplacement(faux))
        db.execute("UPDATE facture SET fichier=?", (relatif.replace(os.sep, "/"),))
        ident = m.un(db, "SELECT id FROM facture")
        self.assertRaisesRegex(m.Erreur, "introuvable", factures.ouvrir, db, ident)

    def test_courriers_absents_signales(self):
        """Avant de recharger une sauvegarde, les courriers dont les PDF manquent sont annoncés, comme les factures."""
        db, _ = self._exemple()
        annee = m.un(db, "SELECT max(annee) FROM exercice")
        db.execute("INSERT INTO courriers(annee,dossier,le) VALUES(?,'2030/Répartition','2030-12-31')", (annee,))
        alertes = lambda: " ".join(
            restauration.apercu(dict(nom=base.sauvegarder("manuelle")), evolution.evoluer)["alertes"]
        )
        self.assertIn("courriers PDF de 1 envoi ", alertes())
        os.makedirs(os.path.join(base.dossier(), "documents", "2030", "Répartition"))
        self.assertNotIn("courriers PDF", alertes())
        db.execute("UPDATE courriers SET dossier='../../ailleurs'")
        self.assertRaisesRegex(m.Erreur, "pas fiables", alertes)

    def test_avances_non_reprises_signalees(self):
        """Un échec de reprise s'affiche sur le tableau de bord, et disparaît quand un nouvel essai réussit."""
        db = self.db
        self.addCleanup(evolution.ECHECS.clear)
        db.execute("INSERT INTO parametre VALUES('avance_fixe','abc'),('avance_fixe_cle','1')")
        evolution.evoluer_et_signaler(db)
        self.assertIn("avances de trésorerie", " ".join(lectures.api_etat(db, {})["avis"]))
        db.execute("UPDATE parametre SET valeur='900' WHERE nom='avance_fixe'")
        evolution.evoluer_et_signaler(db)
        self.assertEqual(lectures.api_etat(db, {})["avis"], [])
