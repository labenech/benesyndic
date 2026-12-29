"""Relevés de banque et rapprochement."""

import base64

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import metier as m
import releves
import utilitaires
from comptabilite import outils
from web import banque, exercices, lectures, saisies


class TestBanque(Copropriete):
    PDF = [
        [
            [30, 800, 150, "RELEVE DE COMPTE"],
            [300, 780, 200, "du 05.03.2030 au 04.04.2030"],
            [30, 760, 200, "IBAN : FR76 3000 6000 0112 3456 7890 189"],
            [30, 700, 25, "DATE"],
            [200, 700, 40, "LIBELLE"],
            [350, 700, 40, "VALEUR"],
            [420, 700, 35, "DEBIT"],
            [500, 700, 40, "CREDIT"],
            [30, 685, 25, "04.03"],
            [200, 685, 60, "ANCIEN SOLDE"],
            [500, 685, 40, "1 000,00"],
            [30, 670, 25, "10.03"],
            [70, 670, 90, "VIR SEPA M DUPONT"],
            [350, 670, 40, "10.03.30"],
            [510, 670, 30, "50,25"],
            [75, 660, 120, "LIBELLE:appel, solde de 12,00"],
            [30, 645, 25, "12.03"],
            [70, 645, 60, "CHQ. 0000001"],
            [350, 645, 40, "12.03.30"],
            [415, 645, 45, "1 200,00"],
            [540, 630, 30, "CODE99"],
        ],
        [
            [30, 800, 25, "DATE"],
            [200, 800, 40, "LIBELLE"],
            [420, 800, 35, "DEBIT"],
            [500, 800, 40, "CREDIT"],
            [300, 780, 40, "TOTAUX"],
            [415, 780, 45, "1 200,00"],
            [500, 780, 40, "1 050,25"],
            [30, 765, 25, "04.04"],
            [200, 765, 60, "SOLDE EN EUROS"],
            [425, 765, 30, "149,75"],
            [30, 740, 200, "Les sommes figurant sur ce compte"],
        ],
    ]

    def test_reglements_reconnus(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("UPDATE coproprietaire SET nom='DURAND' WHERE numero='1'")
        db.execute("UPDATE coproprietaire SET nom='MARTIN' WHERE numero='2'")
        db.execute("UPDATE coproprietaire SET nom='PETIT' WHERE numero='3'")
        db.execute("INSERT OR REPLACE INTO journal VALUES('BQ','Banque','512100')")
        for c, montant in (("451", 5000), ("452", 7000), ("453", 7000)):
            m.virement(db, "2030-01-01", "AP", "Appel de fonds sur budget 2030-1", c, "701001", montant, 1)
        m.virement(db, "2030-07-01", "AP", "Appel de fonds sur budget 2030-2", "451", "701001", 6000, 1)
        r = lectures.api_reste_du(db, dict(compte="451"))
        self.assertEqual(([x["reste"] for x in r["dettes"]], r["solde"]), ([5000, 6000], 11000))
        ops = [
            ("0110", "50.00", "VIR DURAND"),
            ("0112", "70.00", "VIREMENT RECU"),
            ("0701", "60.00", "VIR DURAND"),
            ("0702", "33.00", "VIR MARTIN"),
        ]
        ofx = (
            "<OFX><STMTRS><BANKTRANLIST>"
            + "".join(f"<STMTTRN><DTPOSTED>2030{j}<TRNAMT>{v}<NAME>{n}</STMTTRN>" for j, v, n in ops)
            + "</BANKTRANLIST></STMTRS></OFX>"
        )
        releves.importer(db, "512100", "x.ofx", contenu=base64.b64encode(ofx.encode()).decode())
        a, b, c, d = releves.etat(db, "512100")["operations"]
        self.assertEqual(
            [(x["reglement"]["sur"], [y["compte"] for y in x["reglement"]["choix"]]) for x in (a, b, c)],
            [(True, ["451"]), (False, ["452", "453"]), (True, ["451"])],
        )
        self.assertEqual(c["reglement"]["choix"][0]["libelle"], "Règlement appel de fonds 2030-2")
        self.assertNotIn("reglement", d)  # le nom est reconnu, mais pas le montant
        self.assertEqual(
            db.execute("SELECT count(*) FROM ecriture WHERE journal='BQ'").fetchone()[0], 0
        )  # rien sans validation
        banque.post_releve_reglements(
            db,
            dict(
                reglements=[
                    dict(ligne=o["id"], tiers=t, libelle="Règlement") for o, t in ((a, "451"), (b, "453"), (c, "451"))
                ]
            ),
        )
        self.assertEqual([m.solde(db, x) for x in ("451", "452", "453")], [0, 7000, 0])
        e = releves.etat(db, "512100")
        self.assertEqual([bool(o["liees"]) for o in e["operations"]], [True, True, True, False])
        self.assertRaises(
            m.Erreur,
            banque.post_releve_reglements,
            db,
            dict(reglements=[dict(ligne=a["id"], tiers="451", libelle="x")]),
        )
        # Même montant déjà saisi par ailleurs : proposition non cochée.
        self.assertEqual(releves.correspond([dict(reste=5), dict(reste=7)], 13), [])

    def test_ancien_reglement_du_meme_montant(self):
        """Deux appels égaux : le règlement du premier, déjà saisi, ne masque pas celui du second."""

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("UPDATE coproprietaire SET nom='DURAND' WHERE numero='1'")
        for date in ("2030-01-01", "2030-06-01"):
            m.virement(db, date, "AP", "Appel de fonds", "451", "701001", 5000, 1)
        m.virement(db, "2030-01-10", "OD", "Règlement DURAND", "512100", "451", 5000)
        ofx = "<OFX><STMTRS><BANKTRANLIST><STMTTRN><DTPOSTED>20300605<TRNAMT>50.00<NAME>VIR DURAND</STMTTRN></BANKTRANLIST></STMTRS></OFX>"
        releves.importer(db, "512100", "x.ofx", contenu=base64.b64encode(ofx.encode()).decode())
        o = releves.etat(db, "512100")["operations"][0]
        self.assertEqual((o.get("proposee"), o["reglement"]["sur"]), (None, True))
        db.execute(
            "DELETE FROM ecriture WHERE date='2030-06-01'"
        )  # plus rien n'est dû : l'ancien règlement est bien le candidat
        self.assertIn("proposee", releves.etat(db, "512100")["operations"][0])

    def test_interets_du_livret(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("INSERT OR REPLACE INTO journal VALUES('BQ','Banque','512100')")
        for c, nom in (("512200", "Livret"), ("716000", "Produits financiers"), ("105000", "Fonds de travaux")):
            db.execute("INSERT OR IGNORE INTO compte(numero,libelle) VALUES(?,?)", (c, nom))
        ofx = "<OFX><STMTRS><BANKTRANLIST><STMTTRN><DTPOSTED>20301130<TRNAMT>12.40<NAME>INTÉRÊTS 2030</STMTTRN><STMTTRN><DTPOSTED>20301201<TRNAMT>-3.00<NAME>INTERETS DEBITEURS</STMTTRN></BANKTRANLIST></STMTRS></OFX>"
        releves.importer(db, "512200", "x.ofx", contenu=base64.b64encode(ofx.encode("cp1252")).decode())
        lire = lambda: releves.etat(db, "512200")["operations"]
        o = lire()[0]
        self.assertEqual(
            (o["interets"]["fonds"], o["interets"]["cle"], o["interets"]["deja"], "interets" in lire()[1]),
            (None, None, None, False),
        )
        self.assertRaises(m.Erreur, banque.post_releve_interets, db, dict(ligne=o["id"], fonds="701001", cle=1))
        self.assertRaises(m.Erreur, banque.post_releve_interets, db, dict(ligne=o["id"], fonds="105000", cle=99))
        p = banque.post_releve_interets(db, dict(ligne=o["id"], fonds="105000", cle=1, libelle="Intérêts 2030"))[
            "piece"
        ]
        self.assertEqual([m.solde(db, c) for c in ("512200", "716000", "105000")], [1240, 0, -1240])
        self.assertEqual(
            {tuple(r) for r in db.execute("SELECT date, cle FROM ecriture WHERE piece=?", (p,))}, {("2030-11-30", 1)}
        )
        self.assertTrue(lire()[0]["liees"])
        # Les choix sont gardés ; une fois le rapprochement défait, les deux écritures s'annulent ensemble.
        releves.defaire(db, o["id"])
        m.supprimer_piece(db, p)
        self.assertEqual([m.solde(db, c) for c in ("512200", "716000", "105000")], [0, 0, 0])
        self.assertEqual((lire()[0]["interets"]["fonds"], lire()[0]["interets"]["cle"]), ("105000", 1))
        # Sans réglage, on reprend les derniers intérêts enregistrés ; un montant voisin à la même époque est signalé.
        db.execute("DELETE FROM parametre WHERE nom LIKE 'interets%'")
        m.virement(db, "2030-11-20", "OD", "Intérêts", "512200", "716000", 1200, 1)
        m.virement(db, "2030-11-20", "OD", "Intérêts", "716000", "105000", 1200, 1)
        x = lire()[0]["interets"]
        self.assertEqual((x["fonds"], x["cle"], x["deja"]["montant"]), ("105000", 1, 1200))
        banque.post_releve_interets(db, dict(ligne=o["id"], fonds="", cle=1))
        self.assertEqual((m.solde(db, "716000"), m.solde(db, "105000")), (-1240, -1200))

    def test_date_de_la_banque(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        m.virement(db, "2030-06-19", "OD", "Règlement DURAND", "512100", "451", 10000)
        self._releve("512100", [("20300331", "100.00", "VIR DURAND"), ("20300625", "-1.00", "FRAIS")])
        o = releves.etat(db, "512100")["operations"][0]
        self.assertEqual((o["sur"], o["jours"]), (False, 80))
        banque.post_date_banque(db, dict(ligne=o["id"], ecriture=o["proposee"]["id"]))
        o = releves.etat(db, "512100")["operations"][0]
        self.assertEqual((o["sur"], o["jours"], o["proposee"]["date"]), (True, 0, "2030-03-31"))
        # Le rapprochement validé est gardé quand l'écriture est modifiée ensuite.
        releves.valider(db, [o["id"]], [o["proposee"]["id"]])
        saisies.post_modifier_piece(
            db, dict(ecriture=o["proposee"]["id"], date="2030-03-30", libelle="Règlement", reference="")
        )
        self.assertEqual(releves.etat(db, "512100")["operations"][0]["liees"][0]["date"], "2030-03-30")

    def test_operations_qui_s_annulent(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        r = self._releve(
            "512100",
            [
                ("20300104", "-10.00", "VIREMENT"),
                ("20300125", "10.00", "VIREMENT"),
                ("20300126", "10.00", "AUTRE"),
                ("20300127", "3.00", "X"),
            ],
        )
        e = releves.etat(db, "512100")
        a, b, c, d = [o["id"] for o in e["operations"]]
        self.assertEqual(e["compensations"], [dict(lignes=[a, b], jours=21)])
        self.assertRaises(m.Erreur, banque.post_releve_compenser, db, dict(ligne=a, retour=d))
        banque.post_releve_compenser(db, dict(ligne=a, retour=b))
        e = releves.etat(db, "512100")
        self.assertEqual([o["annulee"] for o in e["operations"]], [b, a, None, None])
        self.assertEqual((e["compensations"], db.execute("SELECT count(*) FROM ecriture").fetchone()[0]), ([], 0))
        self.assertRaises(m.Erreur, banque.post_releve_compenser, db, dict(ligne=a, retour=c))
        p = m.virement(db, "2030-01-25", "OD", "x", "512100", "451", 1000)
        ident = db.execute("SELECT id FROM ecriture WHERE piece=? AND compte='512100'", (p,)).fetchone()[0]
        self.assertRaises(m.Erreur, releves.valider, db, [b], [ident])
        banque.post_releve_separer(db, dict(ligne=b))
        self.assertRaises(m.Erreur, banque.post_releve_separer, db, dict(ligne=b))
        releves.compenser(db, a, b)
        releves.supprimer(db, r)
        self.assertEqual(db.execute("SELECT count(*) FROM releve_annulation").fetchone()[0], 0)

    def test_virement_entre_comptes(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("INSERT OR REPLACE INTO journal VALUES('BQ','Banque','512100')")
        db.execute("INSERT INTO compte(numero,libelle) VALUES('512200','Livret')")
        self._releve("512100", [("20300304", "-500.00", "VIR LIVRET"), ("20300604", "-80.00", "VIR LIVRET")])
        self._releve("512200", [("20300305", "500.00", "VIREMENT RECU")])
        a, b = releves.etat(db, "512100")["operations"]
        self.assertEqual((a["en_face"]["banque"], b["en_face"]), ("512200", None))
        self.assertRaises(m.Erreur, banque.post_releve_virement, db, dict(ligne=a["id"], autre="512100"))
        self.assertRaises(m.Erreur, banque.post_releve_virement, db, dict(ligne=a["id"], autre="701001"))
        r = banque.post_releve_virement(db, dict(ligne=a["id"], autre="512200", libelle="Placement"))
        self.assertTrue(r["deux_cotes"])
        self.assertEqual(
            {
                tuple(x)
                for x in db.execute("SELECT date,compte,debit,credit FROM ecriture WHERE piece=?", (r["piece"],))
            },
            {("2030-03-04", "512200", 50000, 0), ("2030-03-04", "512100", 0, 50000)},
        )
        self.assertTrue(releves.etat(db, "512200")["operations"][0]["liees"])
        self.assertFalse(banque.post_releve_virement(db, dict(ligne=b["id"], autre="512200"))["deux_cotes"])
        self.assertEqual((m.solde(db, "512100"), m.solde(db, "512200")), (-58000, 58000))

    def test_regularisation_sans_operation_bancaire(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        p = m.virement(db, "2030-02-10", "OD", "Régularisation", "512100", "105000", 700)
        ofx = "<OFX><STMTRS><BANKTRANLIST><DTSTART>20300101<DTEND>20300228<STMTTRN><DTPOSTED>20300105<TRNAMT>5.00<NAME>X</STMTTRN></BANKTRANLIST><LEDGERBAL><BALAMT>5.00<DTASOF>20300228</LEDGERBAL></STMTRS></OFX>"
        releves.importer(db, "512100", "x.ofx", contenu=base64.b64encode(ofx.encode()).decode())
        e = releves.etat(db, "512100")
        ident = e["absentes"][0]["id"]
        banque.post_regularisation(db, dict(ecriture=ident, motif="Décision d'assemblée"))
        f = releves.etat(db, "512100")
        self.assertEqual(
            (
                f["absentes"],
                f["regularisations"][0]["motif"],
                f["bilan"]["regularise"],
                f["bilan"]["compta"],
                f["bilan"]["reste"],
            ),
            ([], "Décision d'assemblée", 700, e["bilan"]["compta"], e["bilan"]["reste"]),
        )
        self.assertRaises(m.Erreur, releves.valider, db, [f["operations"][0]["id"]], [ident])
        banque.post_regularisation(db, dict(ecriture=ident, motif=None))
        self.assertEqual(len(releves.etat(db, "512100")["absentes"]), 1)
        banque.post_regularisation(db, dict(ecriture=ident, motif="x"))
        m.supprimer_piece(db, p)
        self.assertEqual(db.execute("SELECT count(*) FROM regularisation").fetchone()[0], 0)

    def test_lire_releves(self):
        import copy

        r = releves.lire_pdf(self.PDF)
        self.assertEqual(
            (r["debut"], r["fin"], r["solde_avant"], r["solde_apres"], r["iban"]),
            ("2030-03-05", "2030-04-04", 100000, -14975, "FR7630006000011234567890189"),
        )
        self.assertEqual(
            [(o["date"], o["libelle"], o["detail"], o["montant"]) for o in r["lignes"]],
            [
                ("2030-03-10", "VIR SEPA M DUPONT", "LIBELLE:appel, solde de 12,00", 5025),
                ("2030-03-12", "CHQ. 0000001", "", -120000),
            ],
        )
        faux = copy.deepcopy(self.PDF)
        faux[0][14][3] = "50,26"
        self.assertRaises(m.Erreur, releves.lire_pdf, faux)
        self.assertRaises(m.Erreur, releves.lire_pdf, [[]])
        attendu = [("2030-03-10", 5025), ("2030-03-12", -120000)]
        csv = "Compte;123\nDate;Libellé;Débit;Crédit\n10/03/2030;Virement;;50,25\n12/03/2030;Chèque;-1 200,00;\n"
        self.assertEqual([(o["date"], o["montant"]) for o in releves.lire_csv(csv)["lignes"]], attendu)
        self.assertEqual(
            [
                (o["date"], o["montant"])
                for o in releves.lire_csv(
                    '"Date","Description","Montant"\n2030-03-12,a,"-1200,00"\n2030-03-10,b,"50,25"\n'
                )["lignes"]
            ],
            attendu,
        )
        ofx = "OFXHEADER:100\n<OFX><STMTRS><BANKTRANLIST><DTSTART>20300305<DTEND>20300404<STMTTRN><DTPOSTED>20300310<TRNAMT>50.25<NAME>Vir &amp; co</STMTTRN><STMTTRN><DTPOSTED>20300312<TRNAMT>-1200.00<NAME>Chq</STMTTRN></BANKTRANLIST><LEDGERBAL><BALAMT>-149.75<DTASOF>20300404</LEDGERBAL></STMTRS></OFX>"
        r = releves.lire_ofx(ofx)
        self.assertEqual(
            (
                r["solde_avant"],
                r["solde_apres"],
                [(o["date"], o["montant"]) for o in r["lignes"]],
                r["lignes"][0]["libelle"],
            ),
            (100000, -14975, attendu, "Vir & co"),
        )
        i = releves.importer(self.db, "512100", "a.csv", contenu=base64.b64encode(csv.encode("cp1252")).decode())
        self.assertFalse(i["controle"])

    def test_rapprochement(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        db.execute("UPDATE compte SET libelle='DUPONT Jean' WHERE numero='451'")
        m.virement(db, "2030-01-01", "OD", "Solde", "512100", "105000", 100000)
        p = m.virement(db, "2030-03-09", "BQ", "Règlement", "512100", "451", 5025)
        for montant in (70000, 50000):
            m.virement(db, "2030-03-01", "BQ", "Facture", "400001", "512100", montant)
        m.virement(db, "2030-03-20", "BQ", "En trop", "512100", "452", 300)
        r = releves.importer(db, "512100", "x.pdf", self.PDF)
        self.assertEqual((r["operations"], r["controle"]), (2, True))
        self.assertRaises(m.Erreur, releves.importer, db, "512100", "x.pdf", self.PDF)
        e = releves.etat(db, "512100")
        vir, chq = e["operations"]
        self.assertTrue(vir["sur"])
        self.assertEqual(
            (vir["proposee"]["montant"], chq["montant"], [x["libelle"] for x in e["absentes"]]),
            (5025, -120000, ["En trop"]),
        )
        self.assertEqual(
            db.execute("SELECT count(*) FROM ecriture WHERE releve IS NOT NULL").fetchone()[0], 0
        )  # rien sans validation
        deux = [x["id"] for x in e["libres"] if x["libelle"] == "Facture"]
        self.assertRaises(m.Erreur, releves.valider, db, [chq["id"]], deux[:1])
        banque.post_releve_valider(
            db,
            dict(
                liens=[
                    dict(lignes=[vir["id"]], ecritures=[vir["proposee"]["id"]]),
                    dict(lignes=[chq["id"]], ecritures=deux),
                ]
            ),
        )
        b = releves.etat(db, "512100")["bilan"]
        self.assertEqual((b["manque"], b["en_trop"], b["compta"], b["banque"]), (0, 300, -14675, -14975))
        self.assertEqual(b["banque"] - b["manque"] + b["en_trop"] + b["reste"], b["compta"])
        self.assertRaises(m.Erreur, m.supprimer_piece, db, p)
        banque.post_pointer(db, dict(id=deux[0], releve=None))
        self.assertEqual(db.execute("SELECT count(*) FROM ecriture WHERE releve IS NOT NULL").fetchone()[0], 1)
        releves.supprimer(db, r["id"])
        self.assertEqual(db.execute("SELECT count(*) FROM ecriture WHERE releve IS NOT NULL").fetchone()[0], 0)

    def test_plusieurs_virements_une_ecriture(self):

        db = self.db
        outils.horloge = lambda: "2030-12-31"
        lire = lambda mois, soldes, *ops: releves.importer(
            db,
            "512100",
            mois,
            contenu=base64.b64encode(
                (
                    "<OFX><STMTRS><BANKTRANLIST><DTSTART>%s01<DTEND>%s28" % (mois, mois)
                    + "".join(f"<STMTTRN><DTPOSTED>{mois}{j}<TRNAMT>{v}<NAME>Epargne</STMTTRN>" for j, v in ops)
                    + f"</BANKTRANLIST><LEDGERBAL><BALAMT>{soldes}<DTASOF>{mois}28</LEDGERBAL></STMTRS></OFX>"
                ).encode()
            ).decode(),
        )
        db.execute("INSERT INTO exercice VALUES(2029,'2029-01-01','2029-12-31',NULL)")
        m.virement(db, "2029-12-20", "OD", "Ancien", "512100", "105000", 500)
        m.virement(db, "2030-02-28", "OD", "Epargne", "512100", "105000", 1000)
        a, b = lire("203001", "10.00", ("05", "5.00")), lire("203002", "15.00", ("05", "5.00"))
        e = releves.etat(db, "512100")
        self.assertEqual(
            [o.get("sur") for o in e["operations"]], [False, None]
        )  # au départ les soldes concordent : « Ancien » est sans doute réglé
        ecriture = [x["id"] for x in e["libres"] if x["montant"] == 1000]
        releves.valider(db, [o["id"] for o in e["operations"]], ecriture)
        e = releves.etat(db, "512100")
        self.assertEqual((e["absentes"], e["bilan"]["reste"], e["bilan"]["compta"]), ([], 0, 1500))
        releves.supprimer(db, a["id"])
        self.assertEqual(db.execute("SELECT count(*) FROM releve_lien").fetchone()[0], 0)
        self.assertIsNone(db.execute("SELECT releve FROM ecriture WHERE id=?", ecriture).fetchone()[0])
        lire("203004", "35.00", ("05", "5.00"))
        e = releves.etat(db, "512100")
        self.assertEqual((e["ruptures"][0]["ecart"], e["bilan"]["trous"]), (1500, 1500))

    def test_banque_premiere_annee(self):
        """Le solde d'ouverture, daté du premier jour, est déjà dans l'ancien solde de la banque."""

        db = self.db
        db.execute("INSERT INTO journal VALUES('AN','AN',NULL)")
        m.ouvrir_soldes(db, {"512100": 5000, "105000": -5000})
        m.virement(db, "2030-01-10", "BQ", "VIR", "512100", "451", 700)
        r = db.execute(
            "INSERT INTO releve(compte,debut,fin,solde_avant,solde_apres,fichier,lu_le) VALUES('512100','2030-01-01','2030-01-31',5000,5700,'r','2030-02-01')"
        ).lastrowid
        db.execute("INSERT INTO releve_ligne(releve,date,libelle,montant) VALUES(?,'2030-01-10','VIR C1',700)", (r,))
        e = releves.etat(db, "512100", True)
        self.assertEqual((e["absentes"], e["bilan"]["reste"], e["ouverts"]), ([], 0, False))

    def test_banque_en_attente(self):
        """Les écritures plus récentes que le dernier relevé sont en attente, sans changer le contrôle du solde."""

        db = self.db
        vir = lambda date, v, lib: m.virement(db, date, "BQ", lib, "512100", "451", v)
        ident = lambda lib: db.execute(
            "SELECT id FROM ecriture WHERE libelle=? AND compte='512100'", (lib,)
        ).fetchone()[0]
        vir("2030-01-10", 700, "Rapprochée")
        vir("2030-01-15", 90, "Jamais passée")
        vir("2030-03-05", 300, "Récente")
        vir("2030-03-06", 40, "Pointée")
        libs = lambda L: [x["libelle"] for x in L]
        self.assertEqual(
            libs(releves.etat(db, "512100", True)["attente"]), ["Rapprochée", "Jamais passée", "Récente", "Pointée"]
        )  # aucun relevé
        self.assertIsNone(releves.non_rapprochees(db, [2030])[2030][0]["fin"])
        r = db.execute(
            "INSERT INTO releve(compte,debut,fin,solde_avant,solde_apres,fichier,lu_le) VALUES('512100','2030-01-01','2030-01-31',0,650,'r','2030-02-01')"
        ).lastrowid
        db.execute(
            "INSERT INTO releve_ligne(releve,date,libelle,montant) VALUES(?,'2030-01-10','VIR',700),(?,'2030-01-20','FRAIS',-50)",
            (r, r),
        )
        db.execute("INSERT INTO releve_lien SELECT id, ? FROM releve_ligne WHERE montant=700", (ident("Rapprochée"),))
        db.execute("UPDATE ecriture SET releve='2030-03-31' WHERE id=?", (ident("Pointée"),))
        e = releves.etat(db, "512100", True)
        self.assertEqual(
            (libs(e["attente"]), libs(e["absentes"]), e["bilan"]["reste"], e["attendu"]),
            (["Récente"], ["Jamais passée"], 0, 990),
        )
        b = releves.non_rapprochees(db, [2030])[2030][0]
        self.assertEqual(
            (b["debut"], b["fin"], libs(b["attente"]), libs(b["absentes"]), libs(b["operations"])),
            ("2030-01-01", "2030-01-31", ["Récente"], ["Jamais passée"], ["FRAIS"]),
        )
        self.assertEqual(lectures.api_controles(db, {})["exercices"][0]["points"], 2)  # l'attente n'est pas à regarder
        rappels = lectures.api_repartition(db, dict(annee=2030))["rappels"]
        self.assertIn("2 opérations non rapprochées avec la banque", rappels)
        self.assertIn("1 écriture en attente du prochain relevé de banque", rappels)
        # L'écriture quitte l'attente quand le relevé suivant est chargé.
        r = db.execute(
            "INSERT INTO releve(compte,debut,fin,solde_avant,solde_apres,fichier,lu_le) VALUES('512100','2030-02-01','2030-03-31',650,990,'s','2030-04-01')"
        ).lastrowid
        db.execute(
            "INSERT INTO releve_ligne(releve,date,libelle,montant) VALUES(?,'2030-03-05','VIR C1',300),(?,'2030-03-06','VIR C1',40)",
            (r, r),
        )
        self.assertEqual(releves.etat(db, "512100", True)["attente"], [])
        # Comptes approuvés : plus rien n'est cherché.
        db.execute("UPDATE exercice SET cloture_le='2031-01-15' WHERE annee=2030")
        self.assertIn(
            "non rapprochées",
            " ".join(exercices.post_approbation_apercu(db, dict(annee=2030))["exercices"][0]["points"]),
        )
        m.approuver(db, 2030)
        self.assertEqual(lectures.api_controle(db, dict(annee=2030))["banque"], [])

    def test_petit_ecart_avec_la_banque(self):
        """Un petit écart est accepté avec une raison, sans changer d'écriture, et reste visible dans le contrôle."""

        db = self.db
        outils.horloge = lambda: "2031-12-31"
        db.execute("INSERT INTO exercice VALUES(2031,'2031-01-01','2031-12-31',NULL)")
        m.virement(db, "2030-02-10", "OD", "Electricite", "616000", "512100", 6640, 1)
        q = m.virement(db, "2031-01-10", "OD", "Autre", "616000", "512100", 1000, 1)
        op = lambda j, v, n: f"<STMTTRN><DTPOSTED>{j}<TRNAMT>{v}<NAME>{n}</STMTTRN>"
        ofx = lambda a, b, ops, solde: base64.b64encode(
            f"<OFX><STMTRS><BANKTRANLIST><DTSTART>{a}<DTEND>{b}{ops}</BANKTRANLIST><LEDGERBAL><BALAMT>{solde}<DTASOF>{b}</LEDGERBAL></STMTRS></OFX>".encode()
        ).decode()
        releves.importer(
            db,
            "512100",
            "a.ofx",
            contenu=ofx("20300201", "20300228", op("20300212", "-62.40", "PRLV ELECTRICITE"), "-62.40"),
        )
        releves.importer(
            db, "512100", "b.ofx", contenu=ofx("20310101", "20310131", op("20310110", "-10.00", "AUTRE"), "-72.40")
        )
        e = releves.etat(db, "512100")
        ligne = e["operations"][0]["id"]
        ident = e["operations"][0]["voisine"]["id"]
        self.assertRaisesRegex(m.Erreur, "raison", releves.valider, db, [ligne], [ident])
        autre = db.execute("SELECT id FROM ecriture WHERE piece=? AND compte='512100'", (q,)).fetchone()[0]
        self.assertRaisesRegex(m.Erreur, "20,00", releves.valider, db, [ligne], [autre], "x")
        releves.valider(db, [ligne], [ident], " montant estimé ")
        self.assertEqual(db.execute("SELECT credit FROM ecriture WHERE id=?", (ident,)).fetchone()[0], 6640)
        f = releves.etat(db, "512100")
        self.assertEqual(
            (f["operations"][0]["ecart"], f["bilan"]["admis"], f["bilan"]["reste"], f["bilan"]["manque"]),
            (dict(montant=400, motif="montant estimé"), -400, 0, 0),
        )
        self.assertFalse([k for k in utilitaires._rapprochements(db)])
        # Exercice clôturé : masqué au départ, sans changer le calcul.
        db.execute("UPDATE exercice SET cloture_le='2031-01-05' WHERE annee=2030")
        g = releves.etat(db, "512100", ouverts=True)
        self.assertEqual(
            (
                len(g["operations"]),
                len(g["releves"]),
                g["cachees"],
                g["bilan"]["admis"],
                g["bilan"]["reste"],
                g["bilan"]["compta"],
            ),
            (1, 1, 2, 0, -400, f["bilan"]["compta"]),
        )
        self.assertEqual(len(releves.etat(db, "512100")["operations"]), 2)
        db.execute("UPDATE exercice SET cloture_le=NULL")
        releves.defaire(db, ligne)
        self.assertEqual(db.execute("SELECT count(*) FROM releve_ecart").fetchone()[0], 0)
