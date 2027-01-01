"""Extranet, dossier de secours et passation."""

import os
import pathlib
import tempfile
import zipfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
import configuration
import courriers
import extranet
import metier as m
import passation
import secours
from comptabilite import outils
from web import catalogue, evolution, lectures, reglages


class TestDossiers(Copropriete):
    def test_relances_dans_l_extranet(self):
        """Chacun ne reçoit que sa relance : le courrier d'origine s'il existe, et il ne change plus après un règlement."""
        db, outils.horloge = self.db, lambda: "2030-06-15"
        imprimer = lambda pieces: [
            pathlib.Path(f).write_text(catalogue.document(db, doc, q) + "%%EOF", encoding="utf-8")
            for f, doc, q in pieces
        ]
        avant = base.DONNEES
        with tempfile.TemporaryDirectory() as tmp:
            try:
                base.DONNEES, racine = os.path.join(tmp, "donnees"), os.path.join(tmp, "Extranet")
                db.execute("UPDATE coproprietaire SET nom='PERSONNE'||numero")
                extranet.regler(db, racine, 2030)
                m.valider_appel(db, "2030-01-01", "budget", "Appel", "701001")
                m.noter_relance(db, "2030-03-01", {"1": 1, "2": 3})
                d = dict(genre="relance", date="2030-03-01", niveaux={"2": 3})
                courriers.creer(db, d, catalogue.lot_de_documents(db, d), catalogue.document, imprimer)
                original = courriers.original(db, d, *courriers.fichiers_relance("2030-03-01", "2", 3))
                self.assertIsNone(courriers.original(db, d, *courriers.fichiers_relance("2030-03-01", "1", 1)))
                pathlib.Path(original).write_text("ORIGINAL %%EOF", encoding="utf-8")
                ranger = lambda: extranet.ranger(db, catalogue.document, imprimer, 99)
                ranger()
                prives = lambda: {
                    f.relative_to(racine).as_posix(): f.read_text(encoding="utf-8")
                    for f in pathlib.Path(racine).rglob("*2030-03-01*.pdf")
                }
                fichiers = prives()
                un_, deux = sorted(fichiers)
                self.assertRegex(un_, "^2 Dossiers privés/1 .*/2030/rappeldereglement_2030-03-01_1.pdf$")
                self.assertRegex(deux, "^2 Dossiers privés/2 .*/2030/miseendemeuredepayer_2030-03-01_2.pdf$")
                self.assertEqual(fichiers[deux], "ORIGINAL %%EOF")
                # Un règlement daté d'avant, ou l'original perdu : ce qui est en ligne ne bouge pas.
                for n in ("1", "2"):
                    compte = db.execute("SELECT compte FROM coproprietaire WHERE numero=?", (n,)).fetchone()[0]
                    m.virement(db, "2030-02-01", "OD", "Règlement", "512100", compte, 10)
                os.remove(original)
                self.assertEqual(ranger()["faits"], 0)
                self.assertEqual(prives(), fichiers)
                # Décochée, elle est retirée.
                extranet.choisir(db, "relance:1:2030-03-01:1", False)
                ranger()
                self.assertEqual(set(prives()), {deux})
                # La répartition arrive d'office après la clôture, le courrier d'origine d'abord, et part si elle est annulée.
                parts = lambda: {
                    f.parent.parent.name[0]: f.read_text(encoding="utf-8")
                    for f in pathlib.Path(racine).rglob("2030/repartitiondescharges_2030_*.pdf")
                }
                ranger()
                self.assertEqual(parts(), {})
                outils.horloge = lambda: "2031-01-15"
                m.cloturer(db, 2030)
                extranet.choisir(db, "repartition:1:2030", False)
                ranger()
                noms = {r["numero"]: r["nom"] for r in m.lignes(db, "SELECT numero, nom FROM coproprietaire")}
                publies = parts()
                self.assertEqual(set(publies), set(noms))
                for n, html in publies.items():
                    self.assertEqual({x for x in noms if noms[x] in html}, {n})
                d = dict(genre="repartition", annee="2030")
                courriers.creer(db, d, catalogue.lot_de_documents(db, d), catalogue.document, imprimer)
                envoye = courriers.original(db, d, "repartitiondescharges_2030_2.pdf")
                pathlib.Path(envoye).write_text("ENVOYÉ %%EOF", encoding="utf-8")
                ranger()
                self.assertEqual(parts()["2"], "ENVOYÉ %%EOF")
                m.annuler_cloture(db, 2030)
                ranger()
                self.assertEqual(parts(), {})
            finally:
                base.DONNEES = avant

    def test_extranet(self):
        """Chaque dossier privé ne reçoit que les appels de son copropriétaire, et les fichiers de l'utilisateur sont gardés."""

        db, avant, outils.horloge = self.db, base.DONNEES, lambda: "2030-06-15"
        imprimer = lambda pieces: [
            pathlib.Path(f).write_text(catalogue.document(db, doc, q), encoding="utf-8") for f, doc, q in pieces
        ]

        def ranger():
            while extranet.ranger(db, catalogue.document, imprimer, 2)["reste"]:
                pass

        def fichiers():
            return {
                os.path.relpath(os.path.join(d, f), racine).replace(os.sep, "/")
                for d, _, fs in os.walk(racine)
                for f in fs
            }

        lire = lambda c: pathlib.Path(racine, *c.split("/")).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            try:
                base.DONNEES, racine = os.path.join(tmp, "donnees"), os.path.join(tmp, "drive", "Extranet")
                for i, nom in enumerate(("ALPHA Anne", "BRAVO Bob", "CHARLIE: Cléa"), 1):
                    db.execute(
                        "UPDATE coproprietaire SET nom=?, email=? WHERE numero=?", (nom, f"{i}@exemple.invalid", str(i))
                    )
                for mauvais in (
                    "Extranet",
                    base.DONNEES,
                    os.path.join(base.DONNEES, "x"),
                    tmp,
                    os.path.join(base.RACINE, "x"),
                    racine,
                ):
                    self.assertRaises(m.Erreur, extranet.regler, db, mauvais, 2030)
                os.mkdir(os.path.dirname(racine))
                extranet.regler(db, racine, 2030)
                m.valider_appel(db, "2030-01-01", "budget", "Appel 1/2", "701001")
                m.virement(db, "2030-02-01", "AC", "Assurance", "616000", "400001", 5000, 1)
                os.makedirs(os.path.join(base.dossier(), "factures", "2030"))
                with open(os.path.join(base.dossier(), "factures", "2030", "a.pdf"), "w") as f:
                    f.write("facture")
                db.execute("INSERT INTO facture VALUES(1,(SELECT max(piece) FROM ecriture),'a','2030/a.pdf','abc')")
                ranger()
                commun, prive = extranet.COMMUN, extranet.PRIVE
                appels = {
                    f"{prive}/{n}/2030/appel1-2_{n[0]}.pdf" for n in ("1 ALPHA Anne", "2 BRAVO Bob", "3 CHARLIE- Cléa")
                }
                self.assertEqual(
                    fichiers(),
                    appels
                    | {
                        f"{commun}/2030/Budget 2030.pdf",
                        f"{commun}/2030/Factures/a.pdf",
                        f"{commun}/Documents généraux/Carnet d'entretien.pdf",
                    },
                )
                for a in appels:
                    presents = {n for n in ("ALPHA", "BRAVO", "CHARLIE") if n in lire(a)}
                    self.assertEqual(len(presents), 1)
                    self.assertIn(presents.pop(), a)
                self.assertNotIn("Réalisé", lire(f"{commun}/2030/Budget 2030.pdf"))
                # Un fichier partagé sous l'ancien nom le garde.
                vieux = f"{prive}/2 BRAVO Bob/2030/2030-01-01 Appel 1-2.pdf"
                os.rename(os.path.join(racine, prive, "2 BRAVO Bob/2030/appel1-2_2.pdf"), os.path.join(racine, vieux))
                db.execute("UPDATE extranet SET chemin=? WHERE cle LIKE 'appel:2:%'", (vieux,))
                ranger()
                self.assertEqual({f for f in fichiers() if "BRAVO" in f}, {vieux})
                # Rien à refaire le lendemain ; un fichier déposé à la main n'est ni remplacé ni supprimé.
                outils.horloge = lambda: "2030-06-16"
                etats = lambda: {d["cle"]: d["etat"] for d in extranet.etat(db, catalogue.document)["docs"]}
                self.assertEqual(set(etats().values()), {"a_jour", "non"})
                main = f"{commun}/2030/Relevé général des dépenses 2030.pdf"
                with open(os.path.join(racine, *main.split("/")), "w", encoding="utf-8") as f:
                    f.write("à la main")
                extranet.choisir(db, "depenses:2030", True)
                self.assertEqual(etats()["depenses:2030"], "bloque")
                # Sur demande, il est remplacé, et seulement lui.
                self.assertRaises(m.Erreur, extranet.remplacer, db, "carnet", catalogue.document)
                reglages.post_extranet_remplacer(db, dict(cle="depenses:2030"))
                self.assertEqual((etats()["depenses:2030"], lire(main)), ("refaire", "à la main"))
                ranger()
                self.assertEqual((etats()["depenses:2030"], "à la main" in lire(main)), ("a_jour", False))
                extranet.choisir(db, "depenses:2030", False)
                ranger()
                with open(os.path.join(racine, *main.split("/")), "w", encoding="utf-8") as f:
                    f.write("à la main")
                extranet.choisir(db, "depenses:2030", True)
                # Une facture décochée disparaît.
                extranet.choisir(db, "facture:abc", False)
                ranger()
                self.assertEqual((lire(main), f"{commun}/2030/Factures/a.pdf" in fichiers()), ("à la main", False))
                # Dossier renommé par l'utilisateur : même dossier. Au nom d'une autre personne : bloqué.
                os.rename(os.path.join(racine, prive, "1 ALPHA Anne"), os.path.join(racine, prive, "1 Mme Alpha"))
                ranger()
                self.assertEqual(
                    sorted(os.listdir(os.path.join(racine, prive))), ["1 Mme Alpha", "2 BRAVO Bob", "3 CHARLIE- Cléa"]
                )
                os.rename(os.path.join(racine, prive, "1 Mme Alpha"), os.path.join(racine, prive, "1 ZOULOU Zoé"))
                self.assertEqual(len(extranet.etat(db, catalogue.document)["problemes"]), 1)
                self.assertNotIn("appel:1:2030-01-01 Appel 1-2", etats())
                os.rename(os.path.join(racine, prive, "1 ZOULOU Zoé"), os.path.join(racine, prive, "1 ALPHA Anne"))
                # Noms d'avant la version 1.23 : les deux dossiers sont renommés, jamais recréés à côté.
                ranger()
                avant_nom, deplacer = fichiers(), lambda x, y: os.rename(
                    os.path.join(racine, x), os.path.join(racine, y)
                )
                numeros = lambda: [os.stat(os.path.join(racine, n)).st_ino for n in (commun, prive)]
                inodes = numeros()
                for n, a in extranet.ANCIENS_NOMS.items():
                    deplacer(n, a)
                    db.execute(
                        "UPDATE extranet SET chemin=?||substr(chemin,?) WHERE chemin LIKE ?", (a, len(n) + 1, n + "/%")
                    )
                db.executescript(next(x for x in base.MISES_A_JOUR if "UPDATE extranet SET chemin" in x))
                self.assertEqual(set(etats().values()) - {"non", "bloque"}, {"a_jour"})
                self.assertEqual(len(extranet.etat(db, catalogue.document)["renommer"]), 2)
                ranger()
                self.assertEqual(
                    (sorted(os.listdir(racine)), fichiers(), numeros()), ([commun, prive], avant_nom, inodes)
                )
                os.mkdir(os.path.join(racine, extranet.ANCIENS_NOMS[commun]))
                self.assertEqual(len(extranet.etat(db, catalogue.document)["problemes"]), 1)
                self.assertRaises(m.Erreur, ranger)
                os.rmdir(os.path.join(racine, extranet.ANCIENS_NOMS[commun]))
                # Vente : l'acquéreur ne voit pas les appels du vendeur, dont l'accès est à retirer.
                for p in extranet.etat(db, catalogue.document)["partages"]:
                    extranet.noter_partage(db, p["cle"], p["mails"])
                db.execute("INSERT INTO compte(numero,libelle) VALUES('454','x')")
                db.execute(
                    "INSERT INTO coproprietaire(numero,nom,compte,email) VALUES('4','DELTA Dan','454','4@exemple.invalid')"
                )
                m.vendre_lot(db, 1, "4", "2030-05-01")
                ranger()
                m.valider_appel(db, "2030-07-01", "budget", "Appel 2/2", "701001")
                ranger()
                self.assertEqual(
                    {
                        f.split("/")[1] + f.split("/")[3]
                        for f in fichiers()
                        if f.startswith(prive) and f[len(prive) + 1] in "14"
                    },
                    {"1 ALPHA Anneappel1-2_1.pdf", "4 DELTA Danappel2-2_4.pdf"},
                )
                p = {x["cle"]: x for x in extranet.etat(db, catalogue.document)["partages"]}
                self.assertEqual(
                    (p["commun"]["ajouter"], p["commun"]["retirer"], p["1"]["retirer"], p["4"]["ajouter"]),
                    (["4@exemple.invalid"], ["1@exemple.invalid"], ["1@exemple.invalid"], ["4@exemple.invalid"]),
                )
            finally:
                base.DONNEES = avant

    def test_passation(self):

        self.assertEqual(passation.echeances("2030-12-31"), {1: "2031-01-15", 2: "2031-01-31", 3: "2031-03-31"})
        self.assertEqual(passation.echeances("2031-01-31")[2], "2031-02-28")
        db, imprimer = self._exemple()
        annee = m.aujourdhui()[:4]  # l'exemple couvre l'année en cours : on se place à la fin de celle-ci
        outils.horloge = lambda: f"{annee}-12-01"
        fin = m.aujourdhui()
        photo = lambda: [
            db.execute(f'SELECT * FROM "{t}"').fetchall()
            for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        ]
        avant = [[tuple(r) for r in t] for t in photo()]
        e = lectures.api_passation(db, dict(fin=fin, annees="10"))
        self.assertEqual([x["numero"] for x in e["etapes"]], [1, 2, 3])
        self.assertTrue(any(not c["ok"] and c["titre"].startswith("Banque") for c in e["controles"]))
        d = dict(fin=fin, annees=10, complements=dict(plans=dict(remis="oui", precision="Dans l'armoire")))
        self.assertRaises(
            m.Erreur,
            passation.commencer,
            db,
            d | dict(complements=dict(cles=dict(precision="Code d'accès 1234"))),
            catalogue.document,
        )
        r = self._jusqu_au_bout(passation.creer, db, d, imprimer)
        with zipfile.ZipFile(r["fichier"]) as z:
            noms = z.namelist()
            bord, ouverture = z.read(passation.BORDEREAU).decode(), z.read(
                passation.DONNEES + "/soldes_ouverture.csv"
            ).decode("utf-8-sig")
            fecs = [z.read(n).decode() for n in noms if "FEC " in n]
        for n in (
            "1 Trésorerie et banque/Situation de trésorerie et RIB.pdf",
            "2 Documents et archives/Carnet d'entretien.pdf",
            "3 État des comptes/État des comptes des copropriétaires.pdf",
            "4 Données réutilisables/ecritures.csv",
        ):
            self.assertIn(n, noms)
        self.assertEqual(sum("/Factures/" in n for n in noms), 1)
        self.assertIn("Dans l&#x27;armoire", bord)
        self.assertIn("Règlement de copropriété", bord)
        self.assertEqual(len(noms), len(set(n.lower() for n in noms)))
        # Les soldes remis sont ceux de la comptabilité, au débit comme au crédit.
        cts = lambda t: int(t.replace(",", "") or 0)
        ls = [l.rsplit(";", 2) for l in ouverture.splitlines()[1:]]
        self.assertEqual(
            sum(cts(l[1]) for l in ls) - sum(cts(l[2]) for l in ls), m.un(db, "SELECT sum(debit-credit) FROM ecriture")
        )
        for t in fecs:
            lignes = [l.split("|") for l in t.split("\r\n") if l]
            self.assertEqual((lignes[0], {len(l) for l in lignes}), (passation.COLONNES_FEC, {18}))
            self.assertEqual(sum(cts(l[11]) for l in lignes[1:]), sum(cts(l[12]) for l in lignes[1:]))
            self.assertEqual([int(l[2]) for l in lignes[1:]], sorted(int(l[2]) for l in lignes[1:]))
        self._sans_secret(r["dossier"])
        self.assertEqual([[tuple(x) for x in t] for t in photo()], avant)  # rien n'a changé dans la base
        self.assertEqual(passation.TRAVAUX, {})
        self.assertRaises(m.Erreur, catalogue.document, db, "bordereau", dict(travail="1"))
        # Une seule étape : ni les documents ni les données des autres.
        r = self._jusqu_au_bout(passation.creer, db, dict(fin=fin, annees=1, etapes=[1]), imprimer)
        with zipfile.ZipFile(r["fichier"]) as z:
            self.assertEqual(
                {n.split("/")[0] for n in z.namelist()},
                {passation.BORDEREAU, passation.LISEZ_MOI, "1 Trésorerie et banque"},
            )
        db.execute("INSERT INTO carnet(rubrique,objet,notes) VALUES('Information','Chaudière','Mot de passe : 1234')")
        self.assertTrue(
            any(c["titre"] == "Mots de passe" for c in lectures.api_passation(db, dict(fin=fin))["controles"])
        )

    def test_dossier_de_secours(self):

        db, imprimer = self._exemple()
        racine = os.path.join(tempfile.mkdtemp(prefix="syndic_tests_"), "Extranet")
        copier = lambda: self._jusqu_au_bout(secours.avancer, db, {}, imprimer)
        regler = lambda **d: reglages.post_secours_reglages(db, d)
        self.assertRaises(m.Erreur, regler, actif=True)  # il faut d'abord un dossier
        extranet.regler(db, racine, 2020)
        ranger = lambda: extranet.ranger(db, catalogue.document, imprimer, 999)
        ranger()
        self.assertFalse(os.path.exists(os.path.join(racine, secours.DOSSIER)))  # désactivé au départ
        self.assertRaises(m.Erreur, copier)
        self.assertEqual(lectures.api_extranet(db, {})["secours"]["actif"], False)
        for d in (dict(mails=["a@x.fr", "b@x.fr", "c@x.fr"]), dict(acces="Mot de passe : abc")):
            self.assertRaises(m.Erreur, regler, actif=True, **d)
        c = extranet.actuels(db)[0]
        db.execute("UPDATE coproprietaire SET emails='confiance@x.fr' WHERE numero=?", (c["numero"],))
        regler(actif=True, mails=["confiance@x.fr"], prevenir="Le conseil syndical", acces="Enveloppe au coffre")
        self.assertIn("aucune copie", secours.rappel(db))
        dossier = os.path.join(racine, secours.DOSSIER)
        os.makedirs(dossier)
        with open(os.path.join(dossier, secours.GUIDE), "w") as f:
            f.write("à moi")
        self.assertRaises(m.Erreur, copier)  # un fichier de l'utilisateur n'est jamais remplacé
        os.rename(os.path.join(dossier, secours.GUIDE), os.path.join(dossier, "à moi.txt"))
        self.assertFalse(copier()["inchange"])
        n = len(self.imprimes)
        self.assertTrue(copier()["inchange"])
        self.assertEqual((len(self.imprimes), secours.rappel(db)), (n, ""))
        with open(os.path.join(dossier, secours.GUIDE), encoding="utf-8") as f:
            self.assertIn("Enveloppe au coffre", f.read())
        # Le mot de passe ne sort nulle part, et rien ne va dans les dossiers partagés.
        self._sans_secret(racine)
        for grand in (extranet.COMMUN, extranet.PRIVE):
            for _, ds, fs in os.walk(os.path.join(racine, grand)):
                self.assertFalse(
                    [x for x in ds + fs if x.endswith((".zip", ".sqlite")) or "assation" in x or "secours" in x]
                )
        self.assertNotIn("secours", str([x["chemin"] for x in extranet.plan(db, racine, 2020)[0]]).lower())
        self.assertNotIn("secours", str(lectures.api_extranet(db, {})["partages"]).lower())
        # Partage noté, puis adresse changée : signalé.
        e = lambda: lectures.api_extranet(db, {})["secours"]
        self.assertEqual(e()["partage"]["ajouter"], ["confiance@x.fr"])
        reglages.post_secours_partage(db, {})
        self.assertEqual((e()["partage"]["ajouter"], e()["partage"]["alertes"], e()["a_jour"]), ([], [], True))
        db.execute("UPDATE coproprietaire SET emails='autre@x.fr' WHERE numero=?", (c["numero"],))
        self.assertEqual((len(e()["partage"]["alertes"]), e()["a_jour"]), (1, False))
        # Trois copies au plus ; ce que l'utilisateur a déposé reste.
        premiere = os.path.join(dossier, e()["copies"][0]["nom"])
        with open(os.path.join(premiere, "note.txt"), "w") as f:
            f.write("à moi")
        for i in range(3):
            db.execute("UPDATE coproprietaire SET telephone=? WHERE numero=?", (str(i), c["numero"]))
            copier()
        self.assertEqual((len(e()["copies"]), os.listdir(premiere)), (3, ["note.txt"]))
        self.assertEqual(
            sorted(x for x in os.listdir(dossier) if x.startswith("Copie"))[-3:],
            sorted(x["nom"] for x in e()["copies"]),
        )
        # Restauration complète depuis ce seul dossier.
        ailleurs = tempfile.mkdtemp(prefix="syndic_tests_")
        with zipfile.ZipFile(os.path.join(dossier, e()["copies"][0]["nom"], secours.APPLICATION)) as z:
            z.extractall(ailleurs)
        attendu, solde = lectures.api_etat(db, {})["ecritures"], m.un(db, "SELECT sum(debit) FROM ecriture")
        base.DONNEES = os.path.join(ailleurs, "BeneSyndic", "donnees")
        evolution.mettre_a_jour()
        x = base.ouvrir()
        self.addCleanup(x.close)
        s = lectures.api_etat(x, {})
        self.assertEqual(
            (
                s["ecritures"],
                m.un(x, "SELECT sum(debit) FROM ecriture"),
                s["secours_actif"],
                s["parametres"]["smtp_pret"],
            ),
            (attendu, solde, False, ""),
        )
        self.assertTrue(os.path.isfile(os.path.join(base.dossier(), "factures", "2030", "f.pdf")))
        self.assertTrue(os.path.isfile(os.path.join(ailleurs, "BeneSyndic", "app", "serveur.py")))
        self.assertEqual(configuration.lire(), dict(enveloppe=dict(plis="3")))
        self.assertEqual(passation.TRAVAUX, {})

    def test_documents_generaux(self):
        """Les fichiers mis dans les documents généraux sont listés et joints au dossier de passation, sans jamais changer."""

        db, imprimer = self._exemple()
        self.assertEqual(lectures.api_passation(db, dict(fin=m.aujourdhui()))["generaux"]["dossier"], "")
        racine = os.path.join(tempfile.mkdtemp(prefix="syndic_tests_"), "Extranet")
        extranet.regler(db, racine, 2020)
        depot = os.path.join(racine, "1 Dossiers communs", "Documents généraux")
        os.makedirs(os.path.join(depot, "Plans"), exist_ok=True)
        contenus = {
            "Règlement de copropriété.pdf": b"%PDF reglement",
            "Plans/RDC.pdf": b"%PDF plan",
            "DPE 2030.pdf": b"%PDF dpe",
            "Divers.gdoc": b"{}",
            "desktop.ini": b"x",
        }
        for n, c in contenus.items():
            with open(os.path.join(depot, *n.split("/")), "wb") as f:
                f.write(c)
        photo = lambda: {
            (d, n): (os.path.getsize(os.path.join(d, n)), os.path.getmtime(os.path.join(d, n)))
            for d, _, ns in os.walk(depot)
            for n in ns
        }
        avant, e = photo(), lectures.api_passation(db, dict(fin=m.aujourdhui()))
        lus = {f["chemin"]: k["cle"] for k in e["a_completer"] for f in k["fichiers"]}
        self.assertEqual(set(lus), set(contenus) - {"desktop.ini"})
        self.assertEqual((lus["Plans/RDC.pdf"], e["generaux"]["present"]), ("plans", True))
        d = dict(fin=m.aujourdhui(), annees=1, complements={})
        r = self._jusqu_au_bout(passation.creer, db, d, imprimer)
        with zipfile.ZipFile(r["fichier"]) as z:
            self.assertEqual(z.read("2 Documents et archives/Documents généraux/Plans/RDC.pdf"), b"%PDF plan")
            self.assertFalse([n for n in z.namelist() if n.endswith((".gdoc", ".ini"))])
            self.assertIn("1 fichier joint", z.read(passation.BORDEREAU).decode())
        self.assertEqual(photo(), avant)
        r = self._jusqu_au_bout(passation.creer, db, d | dict(etapes=[1]), imprimer)
        with zipfile.ZipFile(r["fichier"]) as z:
            self.assertFalse([n for n in z.namelist() if "généraux" in n])
        # Google Drive fermé : la page le dit, et le dossier se crée quand même.
        os.rename(racine, racine + " ailleurs")
        self.assertFalse(lectures.api_passation(db, dict(fin=m.aujourdhui()))["generaux"]["present"])
        self.assertTrue(os.path.isfile(self._jusqu_au_bout(passation.creer, db, d, imprimer)["fichier"]))
