"""Relevés d'eau et répartition."""

import os
import tempfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import assemblee
import base
import courriers
import creation
import documents
import metier as m
from web import catalogue, exercices, lectures, reglages, saisies


class TestEau(Copropriete):
    def test_cles_de_l_eau_hors_des_tantiemes(self):

        db = self.db
        db.execute("INSERT INTO tantieme VALUES(1,199,12)")
        self.assertNotIn("Eau", documents.tantiemes(db))
        self.assertRaises(m.Erreur, assemblee.creer, db, dict(date="2030-07-01", cle=199))

    def test_index_au_fur_et_a_mesure(self):
        """Un index se garde sans les autres ni la facture ; les écritures attendent que tout soit validé."""
        db, api = self.db, lambda: lectures.api_eau(self.db, dict(annee=2030))
        db.execute("INSERT INTO compte(numero,libelle) VALUES('602000','x')")
        ex = db.execute("SELECT * FROM exercice WHERE annee=2030").fetchone()
        noter = lambda lot, ancien, nouveau: exercices.post_index_eau(
            db, dict(annee=2030, lot=lot, ancien=ancien, nouveau=nouveau)
        )
        self.assertEqual(m.manque_eau(db, ex), "")  # eau commune
        for lot in (1, 2, 3):
            exercices.post_compteur_eau(db, dict(lot=lot, present=True))
        exercices.post_compteur_eau(db, dict(lot=3, present=False))
        self.assertEqual(m.lots_compteurs(db), [1, 2])
        self.assertIn("aucun compteur", m.manque_eau(db, ex))
        self.assertRaises(m.Erreur, noter, 3, 0, 5)
        noter(1, 0, 10)
        noter(2, 5, None)
        self.assertEqual([(r["lot"], r["ancien"], r["nouveau"]) for r in api()["releves"]], [(1, 0, 10), (2, 5, None)])
        self.assertEqual(m.manque_eau(db, ex), "la facture d'eau n'est pas enregistrée et il manque le relevé du lot 2")
        m.virement(db, "2030-05-01", "AC", "Eau", "601000", "400001", 3000, 1)
        noter(2, 5, 25)
        self.assertEqual((api()["valide"], m.manque_eau(db, ex)[:9]), (False, "validez l"))
        self.assertRaises(m.Erreur, exercices.post_eau_ecritures, db, dict(annee=2030))
        rs = [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)]
        m.enregistrer_eau(db, 2030, rs, {})
        self.assertEqual((api()["valide"], m.manque_eau(db, ex)), (True, "validez les écritures"))
        noter(2, 5, 26)  # correction après la validation : il faut valider à nouveau
        self.assertEqual((api()["valide"], api()["releves"][1]["nouveau"]), (False, 26))
        self.assertRaises(m.Erreur, exercices.post_eau_ecritures, db, dict(annee=2030))
        m.enregistrer_eau(db, 2030, rs, {})
        exercices.post_compteur_eau(db, dict(lot=3, present=True))  # un compteur de plus
        self.assertEqual((api()["valide"], [r["lot"] for r in api()["releves"]]), (False, [1, 2, 3]))
        exercices.post_compteur_eau(db, dict(lot=3, present=False))
        exercices.post_eau_ecritures(db, dict(annee=2030))
        self.assertEqual(m.manque_eau(db, ex), "")
        self.assertRaises(m.Erreur, noter, 1, 0, 11)

    def test_pdf_de_la_repartition(self):
        """Créé une fois, puis mis de côté si les écritures sont annulées."""
        avant, tmp = base.DONNEES, tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, base, "DONNEES", avant)
        base.DONNEES, db, faits = tmp.name, self.db, []

        def imprimer(pieces):
            for f, doc, q in pieces:
                faits.append(f)
                with open(f, "w", encoding="utf-8") as x:
                    x.write(catalogue.document(db, doc, q) + "%%EOF")

        creer = lambda: courriers.creer_eau(db, dict(annee=2030), catalogue.document, imprimer)
        self.assertRaises(m.Erreur, creer)
        m.virement(db, "2030-05-01", "AC", "Eau", "601000", "400001", 3000, 1)
        self._eau(db, 2030, [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)])
        self.assertEqual((creer(), creer(), len(faits)), (*[dict(fichier="repartitiondeleau_2030.pdf")] * 2, 1))
        self.assertTrue(lectures.api_eau(db, dict(annee=2030))["pdf"])
        exercices.post_eau_annuler(db, dict(annee=2030))
        self.assertIsNone(courriers.pdf_eau(2030))
        self.assertEqual(len(os.listdir(os.path.dirname(faits[0]))), 1)

    def test_eau_sans_facture_refusee(self):
        with self.assertRaises(m.Erreur):
            self._eau(self.db, 2030, [dict(lot=1, ancien=0, nouveau=5)])

    def test_gestion_de_l_eau(self):
        """Le mode est déduit des compteurs déclarés ; en changer n'efface rien et ne touche pas une répartition en cours."""

        db = self.db
        db.execute("INSERT INTO compte(numero,libelle) VALUES('602000','x')")
        self.assertEqual(m.gestion_eau(db), "commune")
        op = lambda: m.virement(db, "2030-05-01", "AC", "Eau", "601000", "400001", 3000, 1)
        op()
        alertes = lambda: [x for x in m.calculer_repartition(db, 2030)["avertissements"] if "eau" in x]
        self.assertEqual(alertes(), [])  # facture commune : une charge ordinaire
        creation.activer_eau(db, [1, 2])
        db.execute("DELETE FROM parametre WHERE nom='gestion_eau'")  # base d'une version antérieure
        self.assertEqual((m.gestion_eau(db), len(alertes())), ("compteurs", 1))
        self._eau(db, 2030, [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)])
        photo = lambda: [
            tuple(r) for t in ("ecriture", "tantieme", "releve_eau", "cle") for r in db.execute(f"SELECT * FROM {t}")
        ]
        avant = photo()
        self.assertRaises(m.Erreur, exercices.post_gestion_eau, db, dict(choix="individuel"))
        self.assertRaises(m.Erreur, exercices.post_gestion_eau, db, dict(choix="autre"))
        m.cloturer(db, 2030)
        exercices.post_gestion_eau(db, dict(choix="individuel"))
        self.assertEqual((m.gestion_eau(db), lectures.api_etat(db, {})["eau_annees"]), ("individuel", [2030]))

        self.assertIn("2030", documents.eau(db, 2030))
        m.annuler_cloture(db, 2030)
        self.assertEqual(photo(), avant)

    def test_abonnement_eau(self):

        db = self.db
        m.virement(db, "2030-05-01", "AC", "Eau", "601000", "400001", 3001, 1)
        rs = [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)]

        def releve(abo):
            if m.eau_validee(db, db.execute("SELECT * FROM exercice").fetchone()):
                exercices.post_eau_annuler(db, dict(annee=2030))
            exercices.post_eau(db, dict(annee=2030, mode="tout", releves=rs, abonnement={"1": abo}))
            return exercices.post_eau_ecritures(db, dict(annee=2030))["total"]

        par_cle = lambda: {
            r[0]: r[1]
            for r in db.execute(
                "SELECT cle, sum(debit-credit) FROM ecriture WHERE compte LIKE '601%' GROUP BY 1 HAVING sum(debit-credit)<>0"
            )
        }
        self.assertEqual(
            (releve(1000), par_cle()), (3001, {m.CLE_EAU: 3001})
        )  # option non choisie : tout à la consommation
        reglages.post_parametres(db, dict(valeurs=dict(eau_abonnement="tantiemes")))
        self.assertEqual((releve(1000), par_cle()), (2001, {1: 1000, m.CLE_EAU: 2001}))
        self.assertEqual(
            [(c["cle"], c["montant"], c["abonnement"]) for c in lectures.api_eau(db, dict(annee=2030))["cles"]],
            [(1, 3001, 1000)],
        )
        self.assertFalse([a for a in m.calculer_repartition(db, 2030)["avertissements"] if "eau" in a])
        for faux in (3002, -1):
            db.execute("SAVEPOINT x")
            self.assertRaises(m.Erreur, releve, faux)
            db.execute("ROLLBACK TO x")
        reglages.post_parametres(db, dict(valeurs=dict(eau_abonnement="")))
        self.assertEqual((releve(1000), par_cle()), (3001, {m.CLE_EAU: 3001}))

    def test_eau_part_commune(self):
        """Le prix vient de la facture, l'écart reste sur la clé commune, et le total distribué est toujours celui des factures."""

        db = self.db
        p = saisies.post_operation(
            db,
            dict(
                genre="facture",
                date="2030-05-01",
                libelle="Eau 40 m3",
                charge="601000",
                tiers="400001",
                cle=1,
                montant=10000,
            ),
        )
        eau = lambda: lectures.api_eau(db, dict(annee=2030))
        rs = [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)]
        calcul = lambda releves=rs, **v: exercices.post_eau_calcul(db, dict(annee=2030, releves=releves) | v)
        self.assertEqual(
            (eau()["propose"]["montant"], eau()["propose"]["m3"], eau()["factures"][0]["lu"]), (10000, 40, True)
        )
        c = calcul(mode="tout")
        self.assertEqual(
            (c["individuel"], c["commun"], round(c["prix"], 4), c["prix_facture"]), (10000, 0, 3.3333, 2.5)
        )
        c = calcul(mode="commun")
        self.assertEqual((c["individuel"], c["commun"], c["prix"], c["parts"]), (7500, 2500, 2.5, {1: 2500, 2: 5000}))
        c = calcul(mode="commun", commun=1000)  # part choisie : le prix suit
        self.assertEqual((c["individuel"], c["commun"], c["propose"], c["prix"]), (9000, 1000, 2500, 3))
        c = calcul(mode="commun", m3=20)  # compteurs au-dessus de la facture
        self.assertEqual((c["individuel"], c["commun"]), (10000, 0))
        self.assertEqual(calcul(mode="commun", m3=20, commun=1000)["individuel"], 9000)
        c = calcul(mode="tout", montant=9000)  # montant réduit : le reste n'est pas perdu
        self.assertEqual((c["individuel"], c["commun"]), (9000, 1000))
        for faux in (
            dict(mode="commun", commun=10000),
            dict(mode="commun", commun=-1),
            dict(mode="commun", m3=0),
            dict(mode="tout", montant=10001),
            dict(mode="x"),
        ):
            self.assertRaises(m.Erreur, calcul, **faux)
        self.assertRaises(m.Erreur, exercices.post_eau_apercu, db, dict(annee=2030))
        ident, avant = eau()["factures"][0]["id"], [tuple(r) for r in db.execute("SELECT * FROM ecriture")]
        self.assertRaises(m.Erreur, exercices.post_facture_eau, db, dict(id=ident, m3=50, abonnement=10001))
        self.assertRaises(m.Erreur, exercices.post_facture_eau, db, dict(id=ident + 1, m3=50, abonnement=None))
        exercices.post_facture_eau(db, dict(id=ident, m3=50, abonnement=1500))
        self.assertEqual(
            (eau()["propose"]["m3"], eau()["propose"]["abonnement"], calcul(mode="commun")["commun"]), (50, 1500, 4000)
        )
        exercices.post_facture_eau(db, dict(id=ident, m3=None, abonnement=None))
        exercices.post_eau(db, dict(annee=2030, mode="commun", releves=rs))
        a = exercices.post_eau_apercu(db, dict(annee=2030))
        self.assertEqual(
            [(e["compte"], e["cle"], e["debit"], e["credit"]) for e in a["ecritures"]],
            [("601000", 1, 0, 7500), ("601001", m.CLE_EAU, 7500, 0)],
        )
        self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM ecriture")], avant)  # l'aperçu n'enregistre rien
        self.assertTrue(any("eau" in x for x in m.calculer_repartition(db, 2030)["avertissements"]))
        self.assertRaises(m.Erreur, documents.eau, db, 2030)
        exercices.post_eau_ecritures(db, dict(annee=2030))
        self.assertTrue(eau()["faites"])
        for f in (exercices.post_eau, exercices.post_eau_ecritures):
            self.assertRaises(m.Erreur, f, db, dict(annee=2030, mode="tout", releves=rs))
        self.assertFalse([x for x in m.calculer_repartition(db, 2030)["avertissements"] if "eau" in x])
        self.assertIn("2,5000 €", documents.eau(db, 2030))
        exercices.post_eau_annuler(db, dict(annee=2030))
        self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM ecriture")], avant)
        self.assertEqual((eau()["valide"], eau()["faites"], eau()["choix"]["mode"]), (True, False, "commun"))
        exercices.post_eau_ecritures(db, dict(annee=2030))
        m.cloturer(db, 2030)
        self.assertRaises(m.Erreur, exercices.post_eau_annuler, db, dict(annee=2030))
        self.assertEqual(db.execute("SELECT sum(debit-credit) FROM ecriture").fetchone()[0], 0)
        self.assertEqual(p is None or bool(p), True)
