"""Pièces, factures, opérations semblables et corrections."""

import base64
import tempfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import avances
import base
import documents
import factures
import metier as m
import modifications
from comptabilite import outils
from web import fiches, lectures, reglages, saisies


class TestEcritures(Copropriete):
    FACTURE = [
        [
            [30, 800, 60, "N° de facture"],
            [200, 800, 40, "Emise le"],
            [30, 788, 90, "AB12-0007"],
            [200, 788, 150, "10.03.2030 Du 01.01.2030 au 09.03.2030"],
            [30, 760, 100, "Prélèvement le 25 mars 2030"],
            [30, 740, 120, "Votre consommation : 42 m³"],
            [30, 700, 50, "Total HT"],
            [200, 700, 30, "1 000,00"],
            [30, 685, 60, "TVA à 5,50%"],
            [200, 685, 30, "600,00"],
            [300, 685, 30, "33,00"],
            [30, 670, 60, "TVA à 20%"],
            [200, 670, 30, "400,00"],
            [300, 670, 30, "80,00"],
            [30, 655, 50, "Total TTC"],
            [200, 655, 40, "1 113,004 €"],
            [30, 600, 200, "TVA intracommunautaire FR32 123 456 789"],
            [30, 580, 200, "Pénalité de 40,00 € en cas de retard"],
        ]
    ]

    def test_repartition_tombe_juste(self):
        for montant in (10000, 1, -10000, 99999, 0):
            r = m.repartir(montant, {1: 333, 2: 333, 3: 333})
            self.assertEqual(sum(r.values()), montant)
            self.assertLessEqual(max(r.values()) - min(r.values()), 1)

    def test_piece_desequilibree_refusee(self):
        with self.assertRaises(m.Erreur):
            m.passer(
                self.db,
                "2030-01-01",
                "OD",
                [dict(compte="512100", debit=5, libelle="x"), dict(compte="451", credit=4, libelle="x")],
            )

    def test_charge_sans_cle_refusee(self):
        with self.assertRaises(m.Erreur):
            m.virement(self.db, "2030-01-01", "AC", "x", "616000", "400001", 100)

    def test_corrections_proposees(self):
        db = self.db
        self.assertEqual(m.propositions(db), [])
        db.execute("INSERT INTO compte(numero,libelle) VALUES('103100','Avances')")
        db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit,credit) VALUES('2015-12-31','RP','Arrondi','472000',5000,0)"
        )
        m.virement(db, "2030-01-02", "BQ", "x", "512100", "451", 700)
        db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES('8','Ancien','400001')")
        db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit,credit) VALUES('2006-12-31','OD','x','400001',0,300)"
        )
        ps = [p["code"] for p in m.propositions(db)]
        self.assertEqual(ps, ["attente:1", "prescrit:8"])
        for p in ps:
            m.appliquer_proposition(db, p)
        self.assertEqual(
            (m.propositions(db), m.solde(db, "400001"), m.solde(db, "103100"), m.solde(db, "472000")), ([], 0, -300, 0)
        )
        with self.assertRaises(m.Erreur):
            m.appliquer_proposition(db, "prescrit:8")

    def test_soldes_de_depart(self):
        with self.assertRaises(m.Erreur):
            m.ouvrir_soldes(self.db, {"512100": 100})
        self.db.execute("INSERT INTO journal VALUES('AN','À nouveau',NULL)")
        m.ouvrir_soldes(self.db, {"512100": 100, "451": -100})
        m.ouvrir_soldes(self.db, {"512100": 300, "451": -300})
        self.assertEqual((m.solde(self.db, "512100"), m.solde(self.db, "451")), (300, -300))

    def test_facture_avec_remise_non_soumise(self):
        """Une pénalité non soumise à la TVA baisse le prix HT : la TVA lue sur la facture dépasse 20 % du HT et reste juste."""

        db = self.db
        rang = lambda y, *ts: [[x, y, 40, t] for x, t in zip((30, 200, 300, 400), ts)]
        lignes = lambda base, tva: [
            [
                [30, 800, 60, "Facture du 10/03/2030"],
                *rang(760, "Consommation HT", "50,00"),
                *rang(745, "Pénalité non soumise à la TVA", "-4,00"),
                *rang(730, "Total HT", "46,00"),
                *rang(715, "TVA à 20 %", base, tva),
                *rang(700, "Total TTC", "56,00"),
            ]
        ]
        lu = factures.lire(lignes("50,00", "10,00"))
        self.assertEqual((lu["montant"], lu["tva"], lu["controle"]), (5600, 1000, True))
        self.assertFalse(factures.lire(lignes("30,00", "10,00"))["controle"])  # 20 % de 30,00 ne font pas 10,00
        op = dict(genre="facture", date="2030-03-10", libelle="x", charge="616000", tiers="400001", cle=1, montant=5600)
        saisies.post_operation(db, op | dict(tva=1000))
        self.assertRaises(m.Erreur, saisies.post_operation, db, op | dict(tva=5600))
        self.assertEqual(sum(d["tva"] for d in m.quote_parts_tva(db, 2030)["detail"]), 1000)

    def test_cle_a_choisir_si_le_fournisseur_en_a_plusieurs(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("INSERT INTO cle(id,libelle) VALUES(2,'Bâtiment A')")
        db.execute("INSERT INTO facture_siren VALUES('123456789','400001')")
        pdf = base64.b64encode(b"%PDF-1.4 x").decode()
        lire = lambda: factures.preparer(db, self.FACTURE, factures.decoder(pdf))
        m.virement(db, "2030-01-10", "AC", "Eau", "601000", "400001", 9000, 1)
        self.assertEqual(lire()["valeurs"]["cle"], 1)
        m.virement(db, "2030-02-10", "AC", "Eau", "601000", "400001", 9000, 2)
        r = lire()
        self.assertNotIn("cle", r["valeurs"])
        self.assertTrue(any("plusieurs clés" in n for n in r["notes"]))
        db.execute("UPDATE cle SET active=0 WHERE id=1")  # clé remplacée : il n'en reste qu'une
        self.assertEqual(lire()["valeurs"]["cle"], 2)

    def test_modifier_une_ecriture(self):

        db = self.db
        db.execute("INSERT INTO cle(id,libelle) VALUES(2,'Bâtiment A')")
        op = dict(
            genre="facture",
            date="2030-03-10",
            libelle="Eau",
            charge="601000",
            tiers="400001",
            cle=1,
            montant=5600,
            tva=300,
            reference="F1",
        )
        p = saisies.post_operation(db, op)["piece"]
        db.execute("INSERT INTO facture(piece,nom,fichier,empreinte) VALUES(?,'f.pdf','2030/f.pdf','x')", (p,))
        ids = [r[0] for r in db.execute("SELECT id FROM ecriture WHERE piece=? ORDER BY id", (p,))]
        db.execute("UPDATE ecriture SET libelle='Autre' WHERE id=?", (ids[1],))
        r = lectures.api_piece(db, dict(ecriture=str(ids[0])))
        self.assertEqual((r["refus"], r["cle_modifiable"], len(r["lignes"])), (None, True, 2))
        saisies.post_modifier_piece(
            db, dict(ecriture=ids[0], date="2030-04-02", libelle="Eau de mars", reference="F2", cle="2")
        )
        lire = lambda: [
            tuple(r)
            for r in db.execute(
                "SELECT date,libelle,reference,cle,debit,credit,tva FROM ecriture WHERE piece=? ORDER BY id", (p,)
            )
        ]
        self.assertEqual(
            lire(),
            [("2030-04-02", "Eau de mars", "F2", 2, 5600, 0, 300), ("2030-04-02", "Autre", "F2", 2, 0, 5600, None)],
        )
        self.assertEqual(db.execute("SELECT count(*) FROM facture WHERE piece=?", (p,)).fetchone()[0], 1)

        self.assertIn(
            "<td>Eau de mars</td><td>Bâtiment A</td>", documents.grand_livre(db, "2030-01-01", "2030-12-31")
        )  # la clé est visible
        self.assertIn("<td>Eau de mars</td><td>Bâtiment A</td>", documents.journal(db, "2030-01-01", "2030-12-31"))
        g = modifications.historique(db)
        self.assertEqual((len(g), len(g[0]["lignes"])), (1, 2))
        modifications.annuler(db, g[0]["groupe"])
        self.assertEqual(lire()[0], ("2030-03-10", "Eau", "F1", 1, 5600, 0, 300))
        self.assertRaises(m.Erreur, modifications.annuler, db, g[0]["groupe"])
        # Refusé : date hors exercice, libellé vide, clé inconnue, appel de fonds, exercice clôturé.
        for d in (dict(date="2050-01-01"), dict(libelle=" "), dict(cle="77")):
            self.assertRaises(
                m.Erreur, saisies.post_modifier_piece, db, dict(ecriture=ids[0], date="2030-04-02", libelle="x") | d
            )
        db.execute("INSERT INTO compte(numero,libelle) VALUES('103100','Avances')")
        a = m.valider_appel(db, "2030-06-01", "autre", "Avance", "103100", [dict(cle=1, montant=3000)])
        e = db.execute("SELECT e.id FROM ecriture e JOIN appel a ON a.piece=e.piece WHERE a.id=?", (a,)).fetchone()[0]
        self.assertIn("appel de fonds", modifications.piece(db, e)["refus"])
        self.assertRaises(m.Erreur, modifications.modifier_piece, db, e, "2030-06-02", "x", "")
        self.assertEqual(avances.etat(db, "2030-12-31")["ecart"], 0)
        db.execute("UPDATE exercice SET cloture_le='2031-05-01' WHERE annee=2030")
        self.assertIn("clôturé", modifications.piece(db, ids[0])["refus"])

    def test_facture(self):

        lu = factures.lire(self.FACTURE)
        self.assertEqual(
            (lu["date"], lu["numero"], lu["montant"], lu["tva"], lu["controle"], lu["preleve"], lu["m3"], lu["sirens"]),
            ("2030-03-10", "AB12-0007", 111300, 11300, True, "2030-03-25", 42, ["123456789"]),
        )
        db, base.DONNEES, avant = self.db, tempfile.mkdtemp(), base.DONNEES
        try:
            db.execute("INSERT INTO fournisseur(numero,nom,compte) VALUES('1','Eaux du Lac','400001')")
            db.execute("UPDATE journal SET compte_banque='512100' WHERE code='BQ'")
            m.virement(db, "2030-01-10", "AC", "Eau 58m3", "601000", "400001", 9000, 1)
            m.virement(db, "2030-01-10", "BQ", "Eau 58m3", "400001", "512100", 9000, 1)
            m.virement(db, "2030-03-08", "AC", "Saisie à la main", "601000", "400001", 111000, 1)
            pdf = base64.b64encode(b"%PDF-1.4 essai").decode()
            r = saisies.post_facture_lire(db, dict(pages=self.FACTURE, contenu=pdf))
            self.assertNotIn("tiers", r["valeurs"])
            r = saisies.post_facture_lire(
                db, dict(pages=[self.FACTURE[0] + [[30, 500, 90, "Les Eaux du lac"]]], contenu=pdf)
            )
            v = r["valeurs"]
            self.assertEqual(
                (v["tiers"], v["charge"], v["cle"], v["libelle"], v["banque"], v["paye_le"], r["sur"]),
                ("400001", "601000", 1, "Saisie à la main", "512100", "2030-03-25", False),
            )
            self.assertTrue(any("Montant différent" in n for n in r["notes"]))
            self.assertEqual(factures._libelle("Eau 58m3", lu), "Eau 42 m3")
            self.assertEqual(factures._libelle("Ménage T4 2029", lu), "Ménage T1 2030")
            op = dict(v, genre="facture", facture=dict(nom="x.pdf", contenu=pdf, sirens=r["sirens"]))
            p = saisies.post_operation(db, op)["piece"]
            self.assertEqual(factures.ouvrir(db, factures.par_piece(db)[p]), b"%PDF-1.4 essai")
            self.assertRaises(m.Erreur, saisies.post_operation, db, op)
            r = saisies.post_facture_lire(
                db, dict(pages=self.FACTURE, contenu=pdf)
            )  # reconnue cette fois par son SIREN
            self.assertEqual((r["valeurs"]["tiers"], r["sur"]), ("400001", True))
            self.assertTrue(
                any("déjà enregistré" in n for n in r["notes"]) and any("Déjà saisie" in n for n in r["notes"])
            )
            m.supprimer_piece(db, p)
            self.assertEqual(factures.par_piece(db), {})
            self.assertRaises(m.Erreur, factures.decoder, base64.b64encode(b"MZ").decode())
            self.assertEqual(saisies.post_facture_lire(db, dict(pages=[[]], contenu=pdf))["valeurs"], {})
        finally:
            base.DONNEES = avant

    def test_operation_semblable(self):

        db = self.db
        chercher = lambda **v: len(
            saisies.post_semblables(
                db, dict(genre="facture", tiers="400001", montant=9000, date="2030-01-20", reference="") | v
            )["semblables"]
        )
        self.assertEqual(chercher(), 0)
        m.virement(db, "2030-01-10", "AC", "Assurance", "616000", "400001", 9000, 1, "F12")
        self.assertEqual(
            (
                chercher(),
                chercher(montant=9001),
                chercher(date="2030-03-20"),
                chercher(montant=1, date="2030-09-01", reference="F12"),
            ),
            (1, 0, 0, 1),
        )
        self.assertEqual((chercher(genre="paiement"), chercher(genre="encaissement", tiers="451")), (0, 0))
        self.assertEqual(
            (
                chercher(genre="od", debit="616000", credit="400001"),
                chercher(genre="od", debit="616000", credit="512100"),
            ),
            (1, 0),
        )
        m.virement(db, "2030-02-10", "BQ", "Assurance", "400001", "512100", 9000)
        self.assertEqual(chercher(date="2030-01-12", banque="512100", paye_le="2030-02-08"), 2)

    def test_joindre_un_pdf(self):

        db, base.DONNEES, avant = self.db, tempfile.mkdtemp(), base.DONNEES
        try:
            p = m.virement(db, "2030-01-10", "AC", "Assurance", "616000", "400001", 9000, 1)
            ecritures = [tuple(r) for r in db.execute("SELECT * FROM ecriture")]
            d = dict(piece=p, nom="x.pdf", contenu=base64.b64encode(b"%PDF-1.4 joint").decode())
            saisies.post_facture_joindre(db, d)
            self.assertEqual(factures.ouvrir(db, factures.par_piece(db)[p]), b"%PDF-1.4 joint")
            self.assertRaises(m.Erreur, saisies.post_facture_joindre, db, d)
            saisies.post_facture_retirer(db, d)
            self.assertEqual(factures.par_piece(db), {})
            self.assertRaises(m.Erreur, saisies.post_facture_joindre, db, d | dict(piece=999))
            self.assertEqual(ecritures, [tuple(r) for r in db.execute("SELECT * FROM ecriture")])
        finally:
            base.DONNEES = avant

    def test_compte_sans_tva(self):
        """0 de TVA d'office sur un compte coché, sauf si une TVA est donnée. Les anciennes écritures ne changent pas."""

        db, outils.horloge = self.db, lambda: "2030-06-15"
        tva = lambda p: db.execute("SELECT tva FROM ecriture WHERE piece=? AND compte='616000'", (p,)).fetchone()[0]
        d = dict(
            genre="facture",
            date="2030-03-01",
            tiers="400001",
            charge="616000",
            cle=1,
            montant=12000,
            libelle="Assurance",
            reference="",
            banque="",
            tva=None,
        )
        avant = saisies.post_operation(db, d)["piece"]
        fiches.post_fiche(db, dict(table="compte", id="616000", valeurs=dict(sans_tva=True)))
        self.assertEqual(
            (
                tva(avant),
                tva(saisies.post_operation(db, d)["piece"]),
                tva(saisies.post_operation(db, d | dict(tva=2000))["piece"]),
            ),
            (None, 0, 2000),
        )
        fiches.post_fiche(db, dict(table="compte", id="616000", valeurs=dict(sans_tva=False)))
        self.assertIsNone(tva(saisies.post_operation(db, d)["piece"]))

    def test_tva(self):

        db = self.db
        op = lambda montant, charge, cle, tva: saisies.post_operation(
            db,
            dict(
                genre="facture",
                date="2030-05-01",
                libelle="Facture",
                charge=charge,
                tiers="400001",
                cle=cle,
                montant=montant,
                tva=tva,
            ),
        )
        self.assertRaises(m.Erreur, op, 12000, "616000", 1, 12000)
        op(12000, "616000", 1, 2000)
        op(3001, "601000", 1, None)
        eau = db.execute("SELECT id FROM ecriture WHERE compte='601000'").fetchone()[0]
        ex = db.execute("SELECT * FROM exercice WHERE annee=2030").fetchone()
        self._eau(db, 2030, [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)])
        # Dans le budget, l'eau réalisée est en face de l'eau prévue, sans ligne à part pour les compteurs.

        eaux = {
            (x["compte"], x["cle"])
            for x in lectures.api_budget(db, dict(annee=2030))["realise"]
            if x["compte"].startswith("601")
        }
        self.assertEqual({c for c, _ in eaux}, {"601000"})
        self.assertNotIn("601001", documents.budget(db, 2030))
        self.assertEqual(
            list(m.depenses_tva(db, ex).values()).count(None), 1
        )  # le virement entre comptes d'eau n'est pas une dépense à compléter
        saisies.post_tva(db, dict(lignes=[dict(id=eau, tva=300)]))
        self.assertRaises(m.Erreur, m.saisir_tva, db, eau + 1, 0)  # ligne du fournisseur
        self.assertEqual(sorted(m.depenses_tva(db, ex).values()), [-300, 300, 300, 2000])
        avant = m.quote_parts_tva(db, 2030)
        self.assertEqual(sum(d["tva"] for d in avant["detail"]), 2300)
        self.assertEqual({d["cle"]: d["tva_depenses"] for d in avant["detail"]}, {1: 2000, m.CLE_EAU: 300})
        self.assertEqual(
            {d["coproprietaire"]: d["tva"] for d in avant["detail"] if d["cle"] == m.CLE_EAU},
            m.repartir(300, {"1": 10, "2": 20}),
        )
        # Colonne toujours présente ; sans suivi, une TVA inconnue laisse la case et les totaux vides.
        self.assertRegex(documents.depenses(db, 2030), r'Total de l&#x27;immeuble</td>.*<td class="n">23,00</td></tr>')
        db.execute("UPDATE ecriture SET tva=NULL WHERE id=?", (eau,))
        sans = documents.depenses(db, 2030)
        self.assertRegex(
            sans,
            r'<tr class="general"><td colspan="2">Total de l&#x27;immeuble</td><td class="n">[^<]+</td><td class="n">0,00</td><td class="n"></td></tr>',
        )
        self.assertIn('<tr class="compte"><td colspan="5">616000 616000</td></tr>', sans)
        self.assertNotIn("à compléter", sans)
        db.execute("UPDATE ecriture SET tva=300 WHERE id=?", (eau,))
        reglages.post_parametres(db, dict(valeurs=dict(tva_depuis="2030")))
        self.assertIn("Dont TVA", documents.depenses(db, 2030, "desc"))
        self.assertNotIn(
            "provisoire", documents.tva(db, 2030, "1")
        )  # l'année est finie : plus de mention sur le papier
        outils.horloge = lambda: "2030-11-30"
        self.assertIn("Relevé provisoire", documents.tva(db, 2030, "1"))
        outils.horloge = lambda: "2031-02-01"
        m.cloturer(db, 2030)
        self.assertEqual(m.quote_parts_tva(db, 2030)["detail"], avant["detail"])
        self.assertNotIn("provisoire", documents.tva(db, 2030, "1"))
