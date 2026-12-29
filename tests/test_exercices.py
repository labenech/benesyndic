"""Contrôle, approbation, arrondis et clôture."""

import base64
import os
import tempfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
import creation
import metier as m
import releves
from comptabilite import outils
from web import exercices, lectures


class TestExercices(Copropriete):
    def test_exercice_decale(self):
        """Un exercice de juillet à juin : calendrier, période et exercice suivant."""

        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "x.sqlite")
            creation.creer(dict(debut="2027-07-01", immeuble="Essai", mois=[7, 1], cles=["Ascenseur"]), chemin)
            db = base.ouvrir(chemin)
            self.assertEqual(
                tuple(db.execute("SELECT annee, debut, fin FROM exercice").fetchone()),
                (2027, "2027-07-01", "2028-06-30"),
            )
            self.assertEqual(m.fin_periode(db, "2027-07-01", "budget"), "2027-12-31")
            self.assertEqual(m.fin_periode(db, "2028-01-01", "budget"), "2028-06-30")
            db.execute("INSERT INTO compte(numero,libelle) VALUES('4520001','A')")
            db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES('20001','A','4520001')")
            db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(1,'20001')")
            db.execute("INSERT INTO tantieme VALUES(1,1,100)")
            db.execute("INSERT INTO budget VALUES(2027,'616000',1,100000),(2027,'105000',1,20000)")
            m.valider_appel(db, "2027-07-01", "budget", "A1", "701001")
            m.valider_appel(db, "2028-01-01", "budget", "A2", "701001")
            self.assertEqual((m.solde(db, "4520001"), m.solde(db, "105000")), (120000, -20000))
            outils.horloge = lambda: "2028-08-01"
            m.cloturer(db, 2027)
            self.assertEqual(
                tuple(db.execute("SELECT debut, fin FROM exercice WHERE annee=2028").fetchone()),
                ("2028-07-01", "2029-06-30"),
            )
            db.close()

    def test_annee_nouvelle_avant_cloture(self):
        m.ouvrir_exercice_courant(self.db)
        self.assertEqual(
            [tuple(r) for r in self.db.execute("SELECT annee, cloture_le FROM exercice")], [(2030, None), (2031, None)]
        )
        m.virement(self.db, "2031-01-05", "BQ", "Règlement", "512100", "451", 100)
        m.virement(self.db, "2030-03-01", "AC", "Assurance", "616000", "400001", 900, 1)
        m.cloturer(self.db, 2030)
        self.assertEqual(self.db.execute("SELECT count(*) FROM exercice").fetchone()[0], 2)

    def test_cloture_anticipee(self):

        db, outils.horloge = self.db, lambda: "2030-12-20"
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        m.virement(db, "2030-03-01", "AC", "Assurance", "616000", "400001", 900, 1)
        with self.assertRaisesRegex(m.Erreur, "31/12/2030"):
            m.cloturer(db, 2030)
        r = lectures.api_repartition(db, dict(annee=2030))
        self.assertTrue(any("intérêts" in x for x in r["rappels"]))
        m.cloturer(db, 2030, True)
        self.assertEqual((m.date_situation(db), lectures.api_etat(db, {})["exercice"]["annee"]), ("2030-12-31", 2031))
        with self.assertRaisesRegex(m.Erreur, "01/01/2031"):
            m.virement(db, "2030-12-28", "BQ", "Frais", "616000", "512100", 100, 1)
        m.virement(db, "2031-01-02", "BQ", "Frais", "616000", "512100", 100, 1)
        m.annuler_cloture(db, 2030)
        self.assertEqual(m.date_situation(db), "2030-12-20")
        m.virement(db, "2030-12-28", "BQ", "Frais", "616000", "512100", 100, 1)
        db.execute("INSERT INTO exercice VALUES(2029,'2029-01-01','2029-12-31',NULL)")
        self.assertRaises(m.Erreur, m.cloturer, db, 2030, True)  # les autres contrôles restent

    def test_arrondis(self):
        """Les petits écarts sont soldés avant la répartition, qui reste exacte ; rien d'autre ne change."""

        db = self.db
        m.virement(db, "2030-03-01", "OD", "Attente", "472000", "512100", 12)
        m.virement(db, "2030-03-01", "OD", "Petit reste", "452", "512100", 60)
        m.virement(db, "2030-03-01", "OD", "Vraie dette", "453", "512100", 5000)
        db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit,credit) VALUES('2030-01-02','OD','Seule','512100',0,25)"
        )
        photo = lambda: [tuple(r) for r in db.execute("SELECT * FROM ecriture ORDER BY id")]
        solde = lambda c: db.execute(
            "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte LIKE ?", (c,)
        ).fetchone()[0]
        avant, a = photo(), m.arrondis(db, 2030)
        # La ligne qui rétablit l'équilibre va sur l'attente : 12 + 25 = 37 à solder ensuite.
        self.assertEqual(
            (a["desequilibre"], [(c["compte"], c["solde"], c["propose"]) for c in a["comptes"]]),
            (-25, [("472000", 37, True), ("452", 60, False)]),
        )
        comptes = ["", "472000", "452"]
        self.assertEqual(len(exercices.post_arrondis_apercu(db, dict(annee=2030, comptes=comptes))["ecritures"]), 5)
        self.assertEqual(photo(), avant)
        self.assertRaises(m.Erreur, m.ecritures_arrondis, db, 2030, ["472000"])
        self.assertRaises(m.Erreur, m.ecritures_arrondis, db, 2030, ["453"])
        exercices.post_arrondis(db, dict(annee=2030, comptes=comptes))
        self.assertEqual(
            (solde("%"), solde("472000"), solde("452"), solde("453"), solde("678000")), (0, 0, 0, 5000, 97)
        )
        self.assertEqual(
            {r[0] for r in db.execute("SELECT date FROM ecriture WHERE id IN (SELECT ecriture FROM arrondi)")},
            {"2030-12-31"},
        )
        seule = db.execute(
            "SELECT id FROM ecriture WHERE id IN (SELECT ecriture FROM arrondi) AND piece IS NULL"
        ).fetchone()[0]
        self.assertNotIn(seule, [e.get("id") for p in m.controler(db, 2030)["points"] for e in p["ecritures"]])
        self.assertRaises(m.Erreur, exercices.post_arrondis, db, dict(annee=2030, comptes=[""]))
        m.cloturer(db, 2030)
        self.assertEqual(
            (
                db.execute("SELECT sum(montant) FROM cloture_ligne WHERE annee=2030").fetchone()[0],
                solde("%"),
                solde("6%"),
            ),
            (97, 0, 0),
        )
        self.assertRaises(m.Erreur, exercices.post_arrondis_annuler, db, dict(annee=2030))
        m.annuler_cloture(db, 2030)
        exercices.post_arrondis_annuler(db, dict(annee=2030))
        self.assertEqual(photo(), avant)
        # Au-dessus du seuil, ce n'est plus un arrondi.
        exercices.post_arrondis_seuil(db, dict(seuil=20))
        a = m.arrondis(db, 2030)
        self.assertEqual(
            (a["desequilibre"], a["trop_grand"], [c["compte"] for c in a["comptes"]]), (0, -25, ["472000"])
        )
        self.assertRaises(m.Erreur, exercices.post_arrondis_seuil, db, dict(seuil=5000))

    def test_controle_a_cheval_et_approuver(self):
        """Un règlement daté de deux exercices n'est pas une anomalie ; les comptes approuvés ne sont plus contrôlés."""

        db = self.db
        db.execute("INSERT INTO exercice VALUES(2029,'2029-01-01','2029-12-31',NULL)")
        cote = lambda date, compte, contre, debit, credit, lib="VIR": db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,contrepartie,debit,credit) VALUES(?,'BQ',?,?,?,?,?)",
            (date, lib, compte, contre, debit, credit),
        )
        cote("2029-12-31", "451", "512100", 0, 7000)
        cote("2030-01-04", "512100", "451", 7000, 0, "Compte 451 VIR")
        a, b = m.controler(db, 2029), m.controler(db, 2030)
        for c, ailleurs in ((a, "2030-01-04"), (b, "2029-12-31")):
            self.assertEqual(
                (
                    c["a_expliquer"],
                    [(p["code"], p["normal"]) for p in c["points"]],
                    c["points"][0]["ecritures"][0]["ailleurs"],
                ),
                (0, [("a_cheval", True)], ailleurs),
            )
        cote("2029-06-01", "452", "512100", 0, 900, "Seule")
        points = lambda: next(x["points"] for x in lectures.api_controles(db, {})["exercices"] if x["annee"] == 2029)
        self.assertEqual(points(), 1)
        avant = [tuple(r) for r in db.execute("SELECT * FROM ecriture")]
        approuver = lambda annee, **v: exercices.post_approuver(db, dict(annee=annee, assemblee="") | v)
        self.assertRaises(m.Erreur, approuver, 2029)  # pas encore clôturé
        db.execute("UPDATE exercice SET cloture_le='2030-03-01' WHERE annee=2029")
        db.execute("INSERT INTO exercice VALUES(2028,'2028-01-01','2028-12-31','2029-03-01')")
        self.assertEqual(
            [
                (x["annee"], len(x["points"]))
                for x in exercices.post_approbation_apercu(db, dict(annee=2029))["exercices"]
            ],
            [(2028, 0), (2029, 1)],
        )
        self.assertRaises(m.Erreur, approuver, 2029, assemblee="2028-05-01")
        self.assertEqual(approuver(2029, assemblee="2030-05-01")["annees"], [2028, 2029])
        self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM ecriture")], avant)
        garde = m.controle(db, 2029)
        self.assertEqual(
            (points(), garde["points"], garde["approuve"]["assemblee"], m.controle(db, 2028)["approuve"]["assemblee"]),
            (0, [], "2030-05-01", ""),
        )
        # Plus aucun calcul pour un exercice approuvé.
        vrai, m.controler = m.controler, None
        try:
            self.assertEqual(m.controle(db, 2029), garde)
        finally:
            m.controler = vrai
        self.assertRaises(m.Erreur, exercices.post_controle, db, dict(annee=2029, comptes={}))
        self.assertRaises(m.Erreur, m.annuler_cloture, db, 2029)
        self.assertRaises(m.Erreur, approuver, 2029)
        exercices.post_annuler_approbation(db, dict(annee=2029))
        self.assertEqual(points(), 1)
        db.execute("DELETE FROM ecriture WHERE libelle='Seule'")
        cote("2029-06-01", "452", "512100", 0, 90, "Centimes")  # arrondi : rien à signaler
        self.assertEqual(points(), 0)

    def test_controle(self):
        db = self.db
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        c = m.controler(db, 2030)
        self.assertEqual((c["ecart"], c["points"]), (0, []))
        db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit) VALUES('2030-02-01','OD','seule','512100',500)"
        )
        self.assertEqual(m.controler(db, 2030)["ecart"], 500)

    def test_annees_cloturees_masquees_au_bord(self):
        """Une opération de décembre qui correspond à une écriture de janvier reste proposée."""

        db = self.db
        outils.horloge = lambda: "2031-12-31"
        db.execute("INSERT INTO exercice VALUES(2031,'2031-01-01','2031-12-31',NULL)")
        db.execute("UPDATE exercice SET cloture_le='2031-01-05' WHERE annee=2030")
        m.virement(db, "2031-01-02", "OD", "Syndic honoraires", "616000", "512100", 5000, 1)
        ofx = "<OFX><STMTRS><BANKTRANLIST><DTSTART>20301201<DTEND>20310115<STMTTRN><DTPOSTED>20301231<TRNAMT>-50.00<NAME>HONORAIRES</STMTTRN></BANKTRANLIST><LEDGERBAL><BALAMT>-50.00<DTASOF>20310115</LEDGERBAL></STMTRS></OFX>"
        releves.importer(db, "512100", "a.ofx", contenu=base64.b64encode(ofx.encode()).decode())
        e = releves.etat(db, "512100", ouverts=True)
        self.assertEqual((len(e["operations"]), e["absentes"], e["bilan"]["reste"]), (1, [], 0))
        self.assertTrue(e["operations"][0]["proposee"])
