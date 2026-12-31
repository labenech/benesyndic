"""Ventes de lots, transfert de charges et état daté."""

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import assemblee
import avances
import documents_ag
import etat_date
import metier as m
from comptabilite import outils
from web import catalogue, evolution, exercices, lectures, reglages, saisies


class TestVentes(Copropriete):
    def test_lots_du_syndicat_neutralises(self):
        db = self.db
        db.execute("INSERT INTO coproprietaire(numero,nom,compte,syndicat) VALUES('9','Syndicat','400001',1)")
        m.vendre_lot(db, 3, "9", "2030-02-01")
        ls = m.preparer_appel(db, "2030-07-01", "budget", compte_credit="701001")
        self.assertEqual({l["lot"] for l in ls}, {1, 2})
        self.assertEqual((sum(l["montant"] for l in ls), ls[0]["total"]), (10000, 666))

        html = documents_ag.presence(db, assemblee.creer(db, dict(date="2030-07-01", cle=1)))
        self.assertIn("lot 3.", html)
        self.assertNotIn("C3", html)
        # Une répartition déjà faite garde tous ses lots.
        db.execute("UPDATE exercice SET cloture_le='2031-01-02'")
        self.assertEqual(len(m.poids_lots(db, 1, 2030)), 3)

    def test_corriger_date_vente(self):
        db = self.db
        m.vendre_lot(db, 3, "2", "2030-03-01")
        m.corriger_date_vente(db, 1, "2030-05-01")
        self.assertEqual(db.execute("SELECT sortie FROM coproprietaire WHERE numero='3'").fetchone()[0], "2030-05-01")
        m.vendre_lot(db, 3, "1", "2030-06-01")
        with self.assertRaises(m.Erreur):
            m.corriger_date_vente(db, 1, "2030-07-01")

    def test_etat_date(self):

        db, outils.horloge = self.db, lambda: "2030-06-15"
        db.execute("INSERT INTO compte(numero,libelle) VALUES('103100','Avances')")
        db.execute("INSERT INTO cle(id,libelle) VALUES(2,'Bâtiment A')")
        db.executemany("INSERT INTO tantieme VALUES(?,2,?)", [(1, 1), (2, 3)])
        db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES('4','C4','400001')")
        m.virement(db, "2030-01-01", "OD", "Avance", "512100", "103100", 10000)
        m.virement(db, "2030-01-01", "OD", "Fonds", "512100", "105000", 3000)
        parts = {x["compte"]: x for x in etat_date.parts_par_lot(db, "2030-06-15")}
        self.assertTrue(parts["103100"]["probleme"] and parts["105000"]["probleme"])  # rien n'est deviné
        regler = lambda **v: reglages.post_etat_date_reglages(db, v)
        self.assertRaises(m.Erreur, regler, fonds={"105000": m.CLE_EAU})
        regler(fonds={"105000": 1})
        # Règle de la version 1.26 : 40 € sur la clé 2, le reste sur la clé 1. Elle devient un montant par lot, une seule fois.
        db.executemany(
            "INSERT INTO parametre VALUES(?,?)",
            [("avance_cle", "1"), ("avance_fixe", "4000"), ("avance_fixe_cle", "2")],
        )
        evolution._convertir_avances(db)
        self.assertEqual(
            {r[0] for r in db.execute("SELECT nom FROM parametre WHERE nom LIKE 'avance%'")},
            {"avance_cle", "avances_reprises"},
        )
        evolution._convertir_avances(db)
        parts = {x["compte"]: x for x in etat_date.parts_par_lot(db, "2030-06-15")}
        self.assertEqual(
            (parts["103100"]["lots"], parts["105000"]["lots"]),
            ({1: 3000, 2: 5000, 3: 2000}, {1: 1000, 2: 1000, 3: 1000}),
        )
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        m.virement(db, "2030-02-01", "BQ", "Règlement", "512100", "452", 1000)
        r = etat_date.calculer(db, [2], "2030-06-15")
        self.assertEqual((sum(r["du"].values()), r["du"]["budget"]), (2333, 2333))
        self.assertEqual([(x["date"], x["montant"]) for x in r["a_venir"]], [("2030-07-01", 3333)])
        self.assertEqual(r["impayes"], 3334 + 2333 + 3333)
        self.assertRaises(m.Erreur, etat_date.calculer, db, [1, 2], "2030-06-15")
        for nature in ("pre", "etat"):
            page = catalogue.document(
                db, "etat-date", dict(nature=nature, lots="2", date="2030-06-15", travaux="Toiture <b>")
            )
            self.assertIn("Toiture &lt;b&gt;", page)
            self.assertIn("50,00", page)
            self.assertNotIn("le reste sur", page)
        # État daté du notaire : frais ajoutés, vendeur débiteur puis à jour.
        rendre = lambda **q: catalogue.document(db, "etat-date", dict(lots="2", date="2030-06-15") | q)
        page = rendre(nature="etat", frais="150", sans_procedure="1", fibre="oui")
        self.assertIn('Total A</td><td class="n">173,33</td>', page)
        self.assertRegex(page, "procédures en cours \\? ☐ oui &nbsp; ☒ non")
        self.assertIn('(D. art. 5, 1° f)</td><td class="n">Néant', page)
        self.assertRaises(m.Erreur, rendre, nature="etat", frais="abc")
        self.assertRegex(rendre(nature="certificat"), "n'est pas libre</b>(.|\n)*23,33 €")
        m.virement(db, "2030-06-10", "BQ", "Solde", "512100", "452", 2333)
        self.assertIn("est libre</b>", rendre(nature="certificat"))
        # Un emprunt dans la comptabilité : sa part par lot n'est pas connue.
        db.execute("INSERT INTO compte(numero,libelle) VALUES('164000','Emprunt')")
        m.virement(db, "2030-06-11", "OD", "Emprunt", "512100", "164000", 5000)
        self.assertRegex(rendre(nature="etat"), '1° f\\)</td><td class="n">À compléter')
        # Un appel sur le compte d'avances ajoute la part de chaque lot ; l'annuler la retire.
        a = m.valider_appel(db, "2030-06-01", "autre", "Avance", "103100", [dict(cle=1, montant=3000)])
        par_lot = lambda date="2030-06-15": avances.etat(db, date)
        self.assertEqual(
            (par_lot()["lots"], par_lot()["ecart"], par_lot("2030-05-01")["lots"]),
            ({1: 4000, 2: 6000, 3: 3000}, 0, {1: 3000, 2: 5000, 3: 2000}),
        )
        m.supprimer_piece(db, db.execute("SELECT piece FROM appel WHERE id=?", (a,)).fetchone()[0])
        self.assertEqual((par_lot()["lots"], par_lot()["ecart"]), ({1: 3000, 2: 5000, 3: 2000}, 0))
        # Un mouvement direct laisse un écart, à répartir sur une clé ; la répartition s'annule.
        m.virement(db, "2030-06-05", "OD", "Affectation", "512100", "103100", 300)
        self.assertEqual(par_lot()["ecart"], 300)
        self.assertTrue(any("3,00" in n for n in etat_date.calculer(db, [2], "2030-06-15")["notes"]))
        saisies.post_avances(db, dict(date="2030-06-15", cle=1))
        self.assertEqual(
            (par_lot()["lots"], par_lot()["ecart"], par_lot("2030-06-04")["ecart"]), ({1: 3100, 2: 5100, 3: 2100}, 0, 0)
        )
        self.assertRaises(m.Erreur, saisies.post_avances, db, dict(date="2030-06-15", cle=1))
        saisies.post_avances(db, dict(date="2030-06-05", annuler="ecart"))
        saisies.post_avances(db, dict(date="2030-06-05", lots={"1": 3300, "2": 5000}))
        self.assertEqual((par_lot()["lots"], par_lot()["ecart"]), ({1: 3300, 2: 5000, 3: 2000}, 0))
        self.assertRaises(m.Erreur, saisies.post_avances, db, dict(date="2030-06-05", lots={"9": 1}))
        self.assertRaises(m.Erreur, saisies.post_avances, db, dict(date="2030-06-05", lots={"1": -1}))
        # À la vente, l'avance suit le lot. Les lots remis au syndicat ne portent plus de part du fonds de travaux.
        db.execute("UPDATE coproprietaire SET syndicat=1 WHERE numero='4'")
        m.vendre_lot(db, 3, "4", "2030-06-10")
        parts = {x["compte"]: x for x in etat_date.parts_par_lot(db, "2030-06-15")}
        self.assertEqual((parts["103100"]["lots"][3], parts["105000"]["lots"]), (2000, {1: 1500, 2: 1500}))

    def test_lot_du_syndicat(self):
        """La fiche du syndicat se crée à la vente, et reste celle du syndicat quand on la modifie."""
        from web import fiches

        db = self.db
        fiches.post_vente(db, dict(lot=3, acquereur="syndicat", date="2030-06-10"))
        lire = lambda k: db.execute(f"SELECT {k} FROM coproprietaire WHERE syndicat").fetchall()
        numero = lire("numero")[0][0]
        self.assertEqual(m.proprietaires(db, "2030-06-11")[3], numero)
        fiches.post_lot(db, dict(numero=9, coproprietaire="syndicat"))
        modifier = lambda n, **v: fiches.post_fiche(db, dict(table="coproprietaire", id=n, valeurs=v))
        modifier(numero, nom="Syndicat", syndicat="0", occupation="loue")
        self.assertEqual([tuple(x) for x in lire("nom, occupation")], [("Syndicat", "")])
        modifier("1", occupation="loue", syndicat="1")
        self.assertEqual(len(lire("numero")), 1)
        self.assertEqual(db.execute("SELECT occupation FROM coproprietaire WHERE numero='1'").fetchone()[0], "loue")
        self.assertRaises(m.Erreur, modifier, "1", occupation="autre")

    def test_avance_a_la_vente(self):
        """Par défaut, aucune écriture. Par le syndicat : le vendeur est crédité, l'acquéreur débité, et tout s'annule."""
        from web import fiches

        db = self.db
        db.execute("INSERT INTO compte(numero,libelle) VALUES('103100','Avances')")
        m.virement(db, "2030-01-01", "OD", "Avance", "512100", "103100", 6000)
        avances.enregistrer(db, "2030-01-01", {1: 1000, 2: 2000, 3: 3000})
        soldes = lambda: tuple(m.solde(db, c) for c in ("453", "452", "103100"))
        vendre = lambda **v: fiches.post_vente(db, dict(lot=3, acquereur="2", date="2030-06-10") | v)
        vente = lambda: lectures.lignes(db, "SELECT max(id) id FROM mutation")[0]["id"]
        vendre()
        self.assertEqual(soldes(), (0, 0, -6000))
        fiches.post_annuler_vente(db, dict(id=vente()))
        vendre(avance="syndicat")
        self.assertEqual(soldes(), (-3000, 3000, -6000))
        self.assertEqual(avances.etat(db, "2030-06-15")["ecart"], 0)
        fiches.post_date_vente(db, dict(id=vente(), date="2030-06-12"))
        self.assertEqual((soldes(), m.solde(db, "452", "2030-06-11")), ((-3000, 3000, -6000), 0))
        fiches.post_annuler_vente(db, dict(id=vente()))
        self.assertEqual((soldes(), m.proprietaires(db, "2030-06-15")[3]), ((0, 0, -6000), "3"))
        self.assertRaises(m.Erreur, vendre, avance="syndicat", acquereur="syndicat")
        etat = lambda **q: catalogue.document(db, "etat-date", dict(lots="2", date="2030-06-15", nature="etat") | q)
        self.assertRegex(etat(), 'réserve \\(D. art. 5, 2° a, et 35, 1°\\)</td><td class="n">Entre les parties')
        self.assertIn('Total A + B + C</td><td class="n">0,00', etat())
        self.assertIn('Total A + B + C</td><td class="n">20,00', etat(avance="syndicat"))

    def test_etat_date_repris_du_carnet(self):
        """Assurances, travaux votés et fibre viennent du carnet. Le nom du syndic et le conseil n'en sortent pas."""
        db = self.db
        db.executemany(
            "INSERT INTO carnet(rubrique,objet,prestataire,debut,fin,notes,decision,montant) VALUES(?,?,?,?,?,?,?,?)",
            [
                ("Contrat", "Multirisque", "Compagnie Exemple\n1 rue Haute", "", "2020-01-01", "ABC123", "", 0),
                ("Contrat", "Ménage", "Balai Exemple", "", "", "", "", 0),
                ("Équipement", "Fibre optique", "", "", "", "Oui, en 2019", "", 0),
                ("Travaux prévus", "Toiture", "", "2031", "", "", "2030-03-01", 100000),
                ("Travaux prévus", "Façade", "", "2035", "", "", "", 0),
                ("Diagnostic", "Amiante <x>", "", "2003-01-01", "", "Rien", "", 0),
                ("Conseil syndical", "NOMDUCONSEIL", "", "", "", "", "", 0),
                ("Information", "NOTELIBRE", "", "", "", "", "", 0),
            ],
        )
        db.execute("INSERT INTO parametre VALUES('carnet_syndic_nom','NOMDUSYNDIC')")
        repris = etat_date.depuis_carnet(db)
        self.assertEqual(repris["assurance"], "Multirisque : Compagnie Exemple, 1 rue Haute, n° ABC123")
        self.assertEqual(repris["travaux"], "Toiture, vote du 01/03/2030, année prévue : 2031, coût estimé 1 000,00 €")
        self.assertEqual((repris["fibre"], repris["depassees"]), ("oui", ["Multirisque (01/01/2020)"]))
        for nature in ("pre", "etat"):
            q = dict(lots="2", date="2030-06-15", nature=nature)
            html = catalogue.document(db, "etat-date", q | dict(carnet="1"))
            for texte in ("Balai Exemple", "Amiante &lt;x&gt;", "Toiture"):
                self.assertIn(texte, html)
            self.assertNotRegex(html, "NOMDU|NOTELIBRE")
            self.assertNotIn("Balai Exemple", catalogue.document(db, "etat-date", q))

    def test_vente_avant_l_assemblee(self):
        """La différence de charges va à celui qui est copropriétaire le jour de l'assemblée, jamais les impayés du vendeur."""

        db = self.db
        for i in (4, 5):
            db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", (f"45{i}", "x"))
            db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES(?,?,?)", (str(i), f"C{i}", f"45{i}"))
        db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(4,'1')")  # C1 a les lots 1 et 4
        db.execute("INSERT INTO tantieme VALUES(4,1,1001)")
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        m.valider_appel(db, "2030-07-01", "budget", "A2", "701001")
        m.virement(db, "2030-05-01", "AC", "Facture", "616000", "400001", 26000, 1)
        m.cloturer(db, 2030)
        solde = lambda c: m.solde(db, c)
        avant = {c: solde(c) for c in ("451", "452", "453", "454", "455")}
        photo = [tuple(r) for r in db.execute("SELECT * FROM ecriture ORDER BY id")]
        m.vendre_lot(db, 4, "4", "2031-01-10")
        m.vendre_lot(db, 4, "5", "2031-03-10")  # deux ventes de suite : seul le dernier compte
        m.vendre_lot(db, 2, "4", "2031-06-30")  # après l'assemblée : rien
        self.assertIn("vendu le 10/01/2031", " ".join(m.calculer_repartition(db, 2030)["avertissements"]))
        self.assertRaises(m.Erreur, m.approuver, db, 2030)  # la date de l'assemblée est nécessaire
        self.assertEqual(m.transferts(db, 2030)["a_passer"], [])
        m.approuver(db, 2030, "2031-05-01")
        t = m.transferts(db, 2030)
        self.assertEqual(
            ([(x["vendeur"], x["acquereur"], x["lots"], x["montant"]) for x in t["a_passer"]], t["problemes"]),
            ([("1", "5", [4], 3003)], []),
        )  # 6000 € x 1001/2000
        self.assertTrue(lectures.api_controles(db, {})["exercices"][-1]["transfert"])
        exercices.post_transferts_refuser(db, dict(annee=2030, refuse=True))
        self.assertFalse(lectures.api_controles(db, {})["exercices"][-1]["transfert"])
        exercices.post_transferts(db, dict(annee=2030))
        self.assertEqual(
            {c: solde(c) - v for c, v in avant.items()}, {"451": -3003, "452": 0, "453": 0, "454": 0, "455": 3003}
        )
        self.assertRaises(m.Erreur, exercices.post_transferts, db, dict(annee=2030))
        self.assertRaises(m.Erreur, m.annuler_cloture, db, 2030)
        m.annuler_approbation(db, 2030)
        self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM ecriture ORDER BY id")], photo)
        # Un vendeur qui cède tout : le total de sa différence suit, sans détail par lot.
        m.approuver(db, 2030, "2031-07-15")
        self.assertEqual(
            [(x["vendeur"], x["acquereur"], x["montant"]) for x in m.transferts(db, 2030)["a_passer"]],
            [("1", "5", 3003), ("2", "4", 999)],
        )
        m.annuler_approbation(db, 2030)
        db.execute("UPDATE tantieme SET valeur=500 WHERE lot=4")
        m.approuver(db, 2030, "2031-05-01")
        self.assertEqual((m.transferts(db, 2030)["a_passer"], len(m.transferts(db, 2030)["problemes"])), ([], 1))

    def test_annuler_vente(self):
        db = self.db
        db.execute("UPDATE coproprietaire SET entree='2020-01-01'")
        db.execute("INSERT INTO compte(numero,libelle) VALUES('454','x')")
        db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES('4','C4','454')")
        photo = lambda: [
            tuple(r) for t in ("coproprietaire", "lot", "mutation") for r in db.execute(f"SELECT * FROM {t}")
        ]
        dernier = lambda: db.execute("SELECT max(id) FROM mutation").fetchone()[0]
        avant = photo()
        for acquereur in ("4", "2"):  # nouvel arrivant, puis quelqu'un qui a déjà un lot
            m.vendre_lot(db, 1, acquereur, "2030-03-01")
            m.annuler_vente(db, dernier())
            self.assertEqual(photo(), avant)
        m.vendre_lot(db, 1, "4", "2030-03-01")
        premiere = dernier()
        m.vendre_lot(db, 1, "2", "2030-04-01")
        self.assertRaises(m.Erreur, m.annuler_vente, db, premiere)
        m.annuler_vente(db, dernier())
        m.valider_appel(db, "2030-07-01", "budget", "A2", "701001")
        with self.assertRaisesRegex(m.Erreur, "A2"):
            m.annuler_vente(db, premiere)
        m.supprimer_piece(db, db.execute("SELECT piece FROM appel").fetchone()[0])
        m.annuler_vente(db, premiere)
        self.assertEqual(photo(), avant)

    def test_cloture_avec_vente(self):
        db = self.db
        m.valider_appel(db, "2030-01-01", "budget", "A1", "701001")
        m.vendre_lot(db, 1, "2", "2030-03-01")
        m.valider_appel(db, "2030-07-01", "budget", "A2", "701001")
        m.virement(db, "2030-05-01", "AC", "Assurance", "616000", "400001", 15001, 1)
        m.virement(db, "2030-05-01", "AC", "Eau", "601000", "400001", 3001, 1)
        self._eau(db, 2030, [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)])
        m.cloturer(db, 2030)
        self.assertEqual(db.execute("SELECT sum(debit-credit) FROM ecriture").fetchone()[0], 0)
        self.assertEqual(sum(m.solde(db, f"45{i}") for i in (1, 2, 3)), 15001 + 3001)
        # Le vendeur doit seulement la provision exigible avant la vente.
        self.assertEqual(m.solde(db, "451"), m.repartir(10000, {1: 333, 2: 333, 3: 333})[1])
        for c in ("616000", "601000", "601001", "701001"):
            self.assertEqual(m.solde(db, c), 0)
        with self.assertRaises(m.Erreur):
            m.virement(db, "2030-05-01", "OD", "x", "512100", "400001", 1)
        m.annuler_cloture(db, 2030)
        self.assertEqual(-m.solde(db, "701001"), 20000)

    def test_vente_date_les_copropriétaires(self):
        db = self.db
        db.execute(
            "INSERT INTO coproprietaire(numero,civilite,nom,civilite2,nom2,compte) VALUES('4','M.','X','Mme','Y','400001')"
        )
        m.vendre_lot(db, 1, "4", "2030-03-01")
        r = {c["numero"]: c for c in m.lignes(db, "SELECT * FROM coproprietaire")}
        self.assertEqual((r["1"]["sortie"], r["4"]["entree"], r["4"]["sortie"]), ("2030-03-01", "2030-03-01", ""))
        self.assertEqual(
            (r["4"]["intitule"], r["4"]["nom_complet"], r["1"]["intitule"]), ("M. X et Mme Y", "X et Y", "C1")
        )
