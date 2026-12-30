"""Appels de fonds, budgets, calendrier et relances."""

import tempfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
import documents
import metier as m
from comptabilite import outils
from web import budgets, catalogue, exercices, fiches, lectures


class TestAppels(Copropriete):
    def test_appel_double_refuse(self):
        m.valider_appel(self.db, "2030-01-01", "budget", "A1", "701001")
        with self.assertRaises(m.Erreur):
            m.valider_appel(self.db, "2030-01-01", "budget", "A1", "701001")

    def test_calendrier_par_annee(self):

        db = self.db
        db.execute("INSERT INTO exercice VALUES(2031,'2031-01-01','2031-12-31',NULL)")
        db.execute("INSERT INTO budget VALUES(2031,'616000',1,30000)")
        with self.assertRaisesRegex(m.Erreur, "calendrier des appels 2031 n'est pas défini"):
            m.preparer_appel(db, "2031-01-01", "budget", compte_credit="701001")
        self.assertEqual(m.plan_appels(db, 2031)["calendrier"], [])
        self.assertTrue(
            m.preparer_appel(db, "2031-01-01", "autre", [dict(cle=1, montant=900)], "105000")
        )  # hors budget : pas de calendrier
        budgets.post_echeances(db, dict(annee=2031, comme=2030))
        self.assertEqual(
            sum(l["montant"] for l in m.preparer_appel(db, "2031-01-01", "budget", compte_credit="701001")), 15000
        )
        budgets.post_echeances(db, dict(annee=2031, mois={"1": 25, "4": 25, "7": 25, "10": 25}))
        self.assertEqual((m.calendrier(db, 2030), set(m.calendrier(db, 2031))), ({1: 50, 7: 50}, {1, 4, 7, 10}))
        self.assertRaises(m.Erreur, budgets.post_echeances, db, dict(annee=2031, mois={"1": 60}))
        self.assertRaises(m.Erreur, budgets.post_echeances, db, dict(annee=2036, comme=2030))
        db.execute("UPDATE exercice SET cloture_le='2031-01-02' WHERE annee=2030")
        self.assertRaises(m.Erreur, budgets.post_echeances, db, dict(annee=2030, comme=2031))

    def test_calendrier_des_anciennes_bases(self):
        """Le calendrier unique d'avant devient celui de l'exercice en cours et des suivants déjà appelés."""
        db = base.ouvrir(":memory:")
        db.executescript(base.SCHEMA)
        rang = next(i for i, x in enumerate(base.MISES_A_JOUR) if "echeance_ancienne" in str(x))
        toutes = base.MISES_A_JOUR
        try:
            base.MISES_A_JOUR = toutes[:rang]
            base.mettre_a_niveau(db)
            for a, c in ((2028, "2029-01-02"), (2029, None), (2030, None), (2031, None)):
                db.execute("INSERT INTO exercice VALUES(?,?,?,?)", (a, f"{a}-01-01", f"{a}-12-31", c))
            db.executemany("INSERT INTO echeance VALUES(?,?)", [(1, 40), (6, 60)])
            db.execute("INSERT INTO origine VALUES('echeance','','calendrier','1:40, 6:60')")
            db.execute("INSERT INTO compte(numero,libelle) VALUES('701001','Provisions')")
            db.execute("INSERT INTO journal VALUES('AP','Appels',NULL)")
            db.execute(
                "INSERT INTO ecriture(date,journal,libelle,compte,credit) VALUES('2030-01-01','AP','x','701001',5)"
            )
        finally:
            base.MISES_A_JOUR = toutes
        base.mettre_a_niveau(db)
        self.assertEqual(
            [m.calendrier(db, a) for a in (2028, 2029, 2030, 2031)], [{}, {1: 40, 6: 60}, {1: 40, 6: 60}, {}]
        )
        self.assertEqual(db.execute("SELECT cle FROM origine").fetchone()[0], "2029")
        db.close()

    def test_petit_appel_saute(self):
        """Un petit appel oublié est signalé, un arrondi de quelques centimes ne l'est pas."""
        db = self.db
        db.execute("DELETE FROM echeance")
        for k, p in ((1, 25), (4, 25), (7, 25), (10, 25)):
            db.execute("INSERT INTO echeance VALUES(2030,?,?)", (k, p))
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        ex = m.exiger_ouvert(db, "2030-07-01")
        for budget, manque in ((20000, {1: 5000}), (240, {1: 60}), (20, {})):
            db.execute("UPDATE budget SET montant=?", (budget,))
            db.execute("UPDATE ecriture SET credit=? WHERE compte='701001'", (budget // 4,))
            self.assertEqual(m.appels_sautes(db, ex, 7), ([4], manque))

    def test_appel_saute(self):

        db = self.db
        db.execute("DELETE FROM echeance")
        for k, p in ((1, 25), (4, 25), (7, 25), (10, 25)):
            db.execute("INSERT INTO echeance VALUES(2030,?,?)", (k, p))
        total = lambda ls: sum(l["montant"] for l in ls)
        fonds = lambda d: lectures.api_fonds(db, dict(date=d))
        self.assertEqual(fonds("2030-01-01")["sautes"], [])
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        self.assertEqual(fonds("2030-04-01")["sautes"], [])
        f = fonds("2030-07-01")
        self.assertEqual((f["sautes"], [x["montant"] for x in f["manque"]]), ([4], [5000]))
        self.assertEqual(total(m.preparer_appel(db, "2030-07-01", "budget", compte_credit="701001")), 5000)
        a = m.valider_appel(db, "2030-07-01", "budget", "A3", "701001", rattraper=True)
        self.assertEqual(db.execute("SELECT sum(montant) FROM appel_ligne WHERE appel=?", (a,)).fetchone()[0], 10000)
        # Rattrapé : plus de rappel, et l'appel sauté ne peut pas être passé en double.
        self.assertEqual((fonds("2030-10-01")["sautes"], lectures.api_appels(db, {})["rattrapes"]), ([], ["2030-04"]))
        self.assertRaises(m.Erreur, m.preparer_appel, db, "2030-04-01", "budget", None, "701001")
        self.assertEqual([x["fait"] for x in m.plan_appels(db, 2030)["calendrier"]], [True, True, True, False])
        m.valider_appel(db, "2030-10-01", "budget", "A4", "701001")
        self.assertEqual(db.execute("SELECT sum(credit) FROM ecriture WHERE compte='701001'").fetchone()[0], 20000)
        # Sans rattrapage, l'oubli reste signalé et l'appel sauté reste possible.
        m.supprimer_piece(db, db.execute("SELECT piece FROM appel WHERE id=?", (a,)).fetchone()[0])
        self.assertEqual(m.appels_sautes(db, m.exiger_ouvert(db, "2030-10-01"))[0], [4, 7])
        self.assertEqual(total(m.preparer_appel(db, "2030-04-01", "budget", compte_credit="701001")), 5000)

    def test_total_des_appels_au_centime(self):
        """Les échéances d'une année redonnent exactement le budget, même après un appel sauté."""
        db = self.db
        for montant, parts in (
            (10002, {1: 25, 4: 25, 7: 25, 10: 25}),
            (12345, {1: 33.33, 5: 33.33, 9: 33.34}),
            (99999, {k: 100 / 12 for k in range(1, 13)}),
        ):
            for saute in (None, sorted(parts)[1]):
                with self.subTest(montant=montant, saute=saute):
                    db.execute("SAVEPOINT essai")
                    db.execute("UPDATE budget SET montant=?", (montant,))
                    db.execute("DELETE FROM echeance")
                    db.executemany("INSERT INTO echeance VALUES(2030,?,?)", parts.items())
                    prevu = m.plan_appels(db, 2030)["lignes"][0]["mois"]
                    self.assertEqual(sum(prevu.values()), montant)
                    for k in sorted(set(parts) - {saute}):
                        a = m.valider_appel(db, f"2030-{k:02}-01", "budget", f"A{k}", "701001", rattraper=True)
                        if not saute:
                            appele = m.un(db, "SELECT sum(montant) FROM appel_ligne WHERE appel=?", a)
                            self.assertEqual(appele, prevu[k])
                    self.assertEqual(m.un(db, "SELECT sum(credit) FROM ecriture WHERE compte='701001'"), montant)
                    db.execute("ROLLBACK TO essai")
                    db.execute("RELEASE essai")

    def test_copie_du_budget_au_centime(self):
        db = self.db
        for montant, hausse, attendu in ((12345, 0, 12345), (12345, 2, 12592), (20000, 1.3, 20260), (10000, -5, 9500)):
            db.execute("UPDATE budget SET montant=? WHERE annee=2030", (montant,))
            budgets.post_copier_budget(db, dict(source=2030, cible=2031, hausse=hausse))
            self.assertEqual(m.un(db, "SELECT montant FROM budget WHERE annee=2031"), attendu)

    def test_impayes_plus_ancien_d_abord(self):
        m.valider_appel(self.db, "2030-01-01", "budget", "A1", "701001")
        m.valider_appel(self.db, "2030-07-01", "budget", "A2", "701001")
        m.virement(self.db, "2030-08-01", "BQ", "Chèque", "512100", "452", 4000)
        d = m.impayes(self.db, "452")
        self.assertEqual([x["libelle"] for x in d], ["A2"])
        self.assertEqual(sum(x["reste"] for x in d), m.solde(self.db, "452"))

    def test_appel_budget_sur_701_seulement(self):
        with self.assertRaises(m.Erreur):
            m.valider_appel(self.db, "2030-01-01", "budget", "A1", "105000")

    def test_fonds_de_travaux_appele_avec_le_budget(self):
        db = self.db
        db.execute("INSERT INTO compte(numero,libelle) VALUES('105001','Fonds B')")
        db.execute("INSERT INTO budget VALUES(2030,'105000',1,10001)")
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        self.assertEqual((-m.solde(db, "701001"), -m.solde(db, "105000")), (10000, 5000))
        m.valider_appel(db, "2030-07-01", "budget", "A2", "701001", fonds={"1|105000": "105001"})
        # Le total appelé est exactement le montant voté, même sur deux comptes.
        self.assertEqual((-m.solde(db, "701001"), -m.solde(db, "105000"), -m.solde(db, "105001")), (20000, 5000, 5001))
        self.assertEqual(sum(m.solde(db, f"45{i}") for i in (1, 2, 3)), 30001)
        m.virement(db, "2030-05-01", "AC", "Assurance", "616000", "400001", 15000, 1)
        m.cloturer(db, 2030)
        # À la clôture, le budget est régularisé et le fonds de travaux reste acquis.
        self.assertEqual(sum(m.solde(db, f"45{i}") for i in (1, 2, 3)), 15000 + 10001)
        self.assertEqual(-m.solde(db, "105000") - m.solde(db, "105001"), 10001)
        self.assertEqual(db.execute("SELECT sum(debit-credit) FROM ecriture").fetchone()[0], 0)

    def test_annee_sans_budget_ou_sans_fonds(self):

        db = self.db
        appel = lambda **v: budgets.post_appel_apercu(
            db, dict(date="2030-01-01", nature="budget", compte_credit="701001") | v
        )["alertes"]
        self.assertIn("Aucun fonds de travaux n'est saisi pour 2030", appel()[0])
        autre = dict(nature="autre", compte_credit="105000", postes=[dict(cle=1, montant=900)])
        self.assertIn("2030", appel(**autre)[0])
        db.execute("INSERT INTO budget VALUES(2030,'105000',1,10000)")
        self.assertEqual((appel(), appel(**autre)), ([], []))
        # Le fonds de travaux seul ne suffit pas : l'appel sur budget est refusé, avec l'année en cause.
        db.execute("DELETE FROM budget WHERE compte<>'105000'")
        self.assertRaisesRegex(m.Erreur, "Aucun budget n'est saisi pour 2030", appel)
        self.assertEqual(lectures.api_fonds(db, dict(date="2030-01-01"))["budget"], False)

    def test_plan_des_appels(self):
        """Le budget de l'année et le calendrier : montants appelés, puis montants prévus, égaux à ceux des appels eux-mêmes."""
        db = self.db
        ligne = lambda t: next(x for x in m.plan_appels(db, 2030)["lignes"] if x["type"] == t)
        avant = ligne("budget")
        self.assertEqual((avant["deja"], sum(avant["mois"].values())), (0, avant["vote"]))
        db.execute("INSERT INTO budget(annee,compte,cle,montant) VALUES(2030,'105000',1,30000)")
        self.assertEqual(ligne("fonds")["mois"], {1: 15000, 7: 15000})
        prevu = ligne("budget")["mois"]
        m.valider_appel(db, "2030-01-01", "budget", "Appel 1/2", "701001")
        P = m.plan_appels(db, 2030)
        self.assertEqual(
            [(e["mois"], e["pourcent"], e["fait"]) for e in P["calendrier"]], [(1, 50, True), (7, 50, False)]
        )
        self.assertEqual((ligne("budget")["mois"], ligne("budget")["deja"]), (prevu, prevu[1]))
        # Le fonds de travaux rattrape au prochain appel ce qui n'a pas été appelé.
        f = ligne("fonds")
        self.assertEqual(f["deja"] + f["mois"][7], 30000)
        self.assertEqual(m.plan_appels(db, 2031)["lignes"], [])

    def test_fonds_deja_appele_ou_ecarte(self):
        db = self.db
        db.execute("INSERT INTO budget VALUES(2030,'105000',1,9000)")
        m.valider_appel(db, "2030-01-01", "autre", "Fonds", "105000", [dict(cle=1, montant=9000)])
        self.assertEqual([f["montant"] for f in m.fonds_votes(db, "2030-07-01")], [0])
        db.execute("UPDATE budget SET montant=20000 WHERE compte='105000'")
        m.valider_appel(db, "2030-07-01", "budget", "A2", "701001", fonds={"1|105000": ""})
        self.assertEqual(-m.solde(db, "105000"), 9000)
        with self.assertRaises(m.Erreur):
            m.fonds_votes(db, "2030-07-01", {"1|105000": "616000"})

    def test_budget_verifie_et_modifie(self):

        db, base.DONNEES, avant = self.db, tempfile.mkdtemp(), base.DONNEES
        budget = lambda: {r["compte"]: r["montant"] for r in db.execute("SELECT * FROM budget WHERE annee=2030")}
        try:
            db.execute("INSERT INTO budget_doute VALUES(2030,1)")
            budgets.post_budget_verifie(db, dict(annee=2030, commentaire=" conforme "))
            h = lectures.api_budget(db, dict(annee=2030))["historique"][0]
            self.assertEqual((h["doute"], h["commentaire"], budget()), (0, "conforme", {"616000": 20000}))
            self.assertRaises(m.Erreur, budgets.post_budget_verifie, db, dict(annee=2030))
        finally:
            base.DONNEES = avant

    def test_relances_en_cours(self):
        """Une relance disparaît quand ses sommes sont réglées, et chaque copropriétaire suit son propre niveau."""

        db = self.db
        etat = lambda jour: (setattr(outils, "horloge", lambda: jour), lectures.api_impayes(db, {}))[1]
        niveaux = lambda R: {c["numero"]: c["niveau"] for c in R["impayes"]}
        for c in ("451", "452"):
            m.virement(db, "2030-01-05", "OD", "Appel 1", c, "701001", 10000, 1)
        self.assertEqual(niveaux(etat("2030-02-01")), {"1": 1, "2": 1})
        for _ in range(2):  # imprimée, puis envoyée par mail le même jour : une seule relance
            exercices.post_relance(db, dict(date="2030-02-01", niveaux={"1": 1, "2": 1}))
        R = etat("2030-02-01")
        self.assertEqual((len(R["relances"]), niveaux(R)), (2, {"1": 1, "2": 1}))
        m.virement(db, "2030-03-01", "OD", "Règlement", "512100", "451", 10000)
        for c in ("451", "452"):
            m.virement(db, "2030-04-05", "OD", "Appel 2", c, "701001", 5000, 1)
        R = etat("2030-05-01")
        self.assertEqual(
            (
                [(r["coproprietaire"], r["reste"]) for r in R["relances"]],
                [r["coproprietaire"] for r in R["soldees"]],
                niveaux(R),
            ),
            ([("2", 10000)], ["1"], {"1": 1, "2": 2}),
        )
        exercices.post_relance(db, dict(date="2030-05-01", niveaux={"2": 3}))
        self.assertEqual(niveaux(etat("2030-06-01"))["2"], 3)
        self.assertRaises(m.Erreur, exercices.post_relance, db, dict(date="2030-05-01", niveaux={"2": 4}))
        # Un seul courrier par copropriétaire choisi, chacun à son niveau.
        t = documents.relance(db, "2030-05-01", {"1": 1, "2": 3})
        self.assertTrue("Rappel de règlement" in t and "Mise en demeure de payer" in t)
        self.assertNotIn("Mise en demeure de payer", documents.relance(db, "2030-05-01", {"1": 1}))
        lot = catalogue.lot_de_documents(db, dict(genre="relance", date="2030-05-01", niveaux={"2": 3}))
        self.assertEqual(
            (lot["titre"], lot["nums"], lot["pieces"]["2"][0][2]["niveaux"]),
            ("Mise en demeure de payer du 01/05/2030", ["2"], "2:3"),
        )
        lot = catalogue.lot_de_documents(db, dict(genre="relance", date="2030-05-01", niveaux={"1": 1, "2": 3}))
        self.assertEqual(
            (lot["titre"], [x[0][0] for x in lot["pieces"].values()]),
            (
                "Relance du 01/05/2030",
                ["Rappel_de_règlement_du_01_05_2030_1.pdf", "Mise_en_demeure_de_payer_du_01_05_2030_2.pdf"],
            ),
        )
        # La clôture annule les appels puis inscrit les charges : ce n'est pas un règlement.
        m.passer(
            db,
            "2030-12-31",
            "RP",
            [dict(compte="701001", debit=15000, cle=1, libelle="R"), dict(compte="452", credit=15000, libelle="R")],
        )
        m.passer(
            db,
            "2030-12-31",
            "RP",
            [dict(compte="452", debit=14000, libelle="R"), dict(compte="701001", credit=14000, cle=1, libelle="R")],
        )
        self.assertEqual([r["reste"] for r in etat("2030-12-31")["relances"]], [14000, 10000])
        m.virement(db, "2030-12-31", "OD", "Règlement", "512100", "452", 14000)
        self.assertEqual(etat("2030-12-31")["relances"], [])

    def test_ordre_des_cles_et_annees_de_budget(self):
        db = self.db
        db.executemany("INSERT INTO cle(id,libelle) VALUES(?,'Autre')", [(21,), (22,)])
        ids = [c["id"] for c in m.cles(db)]
        vraies = [i for i in ids if i not in m.CLES_EAU]
        m.deplacer_cle(db, vraies[-1], -1)
        attendu = vraies[:-2] + [vraies[-1], vraies[-2]]
        self.assertEqual([c["id"] for c in m.cles(db) if c["id"] not in m.CLES_EAU], attendu)
        nouvelle = db.execute("INSERT INTO cle(libelle) VALUES('Nouvelle')").lastrowid
        self.assertEqual(m.cles(db)[-1]["id"], nouvelle)
        m.deplacer_cle(db, attendu[0], -1)  # déjà en tête : rien ne change
        self.assertEqual(m.cles(db)[0]["id"], attendu[0])
        self.assertRaises(m.Erreur, m.deplacer_cle, db, m.CLE_EAU, 1)

        maxi = lectures.annee_max(db)
        db.execute("INSERT INTO budget VALUES(?,'601000',1,100)", (maxi,))
        self.assertEqual(lectures.annee_max(db), maxi + 1)

    def test_cles_actives(self):

        db = self.db
        cle = fiches.post_fiche(db, dict(table="cle", id=None, valeurs=dict(libelle="Escalier")))["id"]
        self.assertIn("Escalier", documents.tantiemes(db))
        db.execute("INSERT INTO tantieme VALUES(1,?,7)", (cle,))
        masquer = lambda c: fiches.post_fiche(db, dict(table="cle", id=c, valeurs=dict(active=False)))
        self.assertRaises(m.Erreur, masquer, 1)  # elle sert au budget en cours
        self.assertRaises(m.Erreur, fiches.post_supprimer, db, dict(table="cle", id=cle))
        masquer(cle)
        self.assertNotIn("Escalier", documents.tantiemes(db))
        db.execute("DELETE FROM tantieme WHERE cle=?", (cle,))
        fiches.post_supprimer(db, dict(table="cle", id=cle))
        self.assertIsNone(db.execute("SELECT 1 FROM cle WHERE id=?", (cle,)).fetchone())
