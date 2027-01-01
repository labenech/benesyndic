"""Documents et courriers."""

import os
import tempfile

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
import courriers
import documents
import metier as m
from web import budgets, catalogue, commun, envois, exercices, fiches, pdf, reglages, saisies


class TestDocuments(Copropriete):
    def test_adresse_postale(self):

        c = dict(
            intitule="M. DUPONT-MARTIN Jean-Christophe et Mme DURAND Élisabeth",
            civilite="M.",
            nom="DUPONT-MARTIN Jean-Christophe",
            civilite2="Mme",
            nom2="DURAND Élisabeth",
            adresse1="1 rue de l'Exemple",
            adresse2="Bâtiment B",
            cp="99999",
            ville="Saint-Étienne-l'Œuvre",
        )
        self.assertEqual(
            documents.adresse_postale(c),
            [
                "M. DUPONT-MARTIN Jean-Christophe et",
                "Mme DURAND Élisabeth",
                "1 rue de l'Exemple",
                "Bâtiment B",
                "99999 SAINT ETIENNE L OEUVRE",
            ],
        )

    def test_carnet(self):

        db = self.db
        ajouter = lambda **v: fiches.post_fiche(db, dict(table="carnet", id=None, valeurs=v))
        ajouter(
            rubrique="Contrat", objet="Assurance <b>", prestataire="Assureur\n1 rue X", fin="2030-12-31", notes="n° 1"
        )
        self.assertRaises(m.Erreur, ajouter, rubrique="Autre", objet="x")
        self.assertRaises(m.Erreur, ajouter, rubrique="Travaux", objet="x", debut="20")
        ajouter(rubrique="Travaux", objet="Toiture", debut="2021", montant=487012)
        db.execute("INSERT INTO parametre VALUES('carnet_etages','RDC + 3'),('carnet_cle1','1')")
        db.execute("UPDATE lot SET etage='RDC', coef_nature='0,50' WHERE numero=1")
        calcul = [tuple(r) for r in db.execute("SELECT * FROM tantieme")]
        reglages.post_parametres(
            db, dict(valeurs=dict(carnet_annexe_valeurs="1 = 7777,5", carnet_annexe_note="Note <AG>"))
        )
        self.assertRaises(m.Erreur, reglages.post_parametres, db, dict(valeurs=dict(carnet_annexe_valeurs="lot 1")))
        page = documents.carnet(db)
        self.assertIn('<td class="n">7777,5</td>', page)
        self.assertIn("<p>Note &lt;AG&gt;</p>", page)
        self.assertEqual(calcul, [tuple(r) for r in db.execute("SELECT * FROM tantieme")])
        for texte in (
            "Assurance &lt;b&gt;",
            "<b>Assureur</b><br>1 rue X",
            "31/12/2030",
            "4 870,12 €",
            "RDC + 3",
            "Annexe 1",
        ):
            self.assertIn(texte, page.replace("\u202f", " ").replace("\xa0", " "))
        self.assertEqual(db.execute("SELECT count(*) FROM carnet").fetchone()[0], 2)

    def test_noms_des_courriers(self):
        for titre, nom in (
            ("Appel de fonds sur budget 2026-2", "appeldefondssurbudget_2026-2"),
            ("Appel de fonds 2026-1 (budget et fonds de travaux)", "appeldefondsbudgetetfondsdetravaux_2026-1"),
            ("Répartition des charges 2026", "repartitiondescharges_2026"),
            ("Mise en demeure de payer du 30/12/2026", "miseendemeuredepayer_2026-12-30"),
            ("Appel 1/2", "appel1-2"),
            ("../2026", "courrier_2026"),
        ):
            self.assertEqual(courriers.nom_operation(titre), nom)

    def test_courriers(self):
        """Valider crée les PDF une seule fois ; un échec se reprend sans nouvelle écriture ; l'original est renvoyé tel quel."""

        avant, dossier = (base.DONNEES, pdf.imprimer), tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        base.DONNEES = dossier.name
        os.makedirs(base.dossier())
        db = base.ouvrir()
        self.db.backup(db)
        faits = []

        def imprimer(pieces):
            for f, _, _ in pieces:
                if self.panne and len(faits) >= self.panne:
                    raise m.Erreur("Le navigateur ne répond pas.")
                faits.append(os.path.basename(f))
                with open(f, "wb") as g:
                    g.write(b"%PDF original %%EOF")

        def fermer():
            db.close()
            base.DONNEES, pdf.imprimer = avant

        self.addCleanup(fermer)
        pdf.imprimer, self.panne = imprimer, 2
        photo = lambda: list(db.iterdump())
        d0 = dict(date="2030-01-01", nature="budget", libelle="Appel 1")
        av = photo()
        r = budgets.post_appel_apercu(db, d0)
        self.assertIn(
            "C1",
            (
                commun.APERCUS[r["jeton"]]
                if isinstance(commun.APERCUS[r["jeton"]], str)
                else str(commun.APERCUS[r["jeton"]])
            ),
        )
        self.assertEqual(photo(), av)
        d = dict(genre="appel", id=budgets.post_appel(db, d0)["id"])
        etat = lambda d=d: envois.post_courriers_etat(db, d)
        ecritures = db.execute("SELECT count(*) FROM ecriture").fetchone()[0]
        db.commit()
        self.assertRaises(m.Erreur, envois.creer_courriers, d)
        e = etat()
        self.assertEqual((e["complet"], len(e["manquants"]), bool(e["valide_le"])), (False, 1, True))
        self.panne = 0
        envois.creer_courriers(d)
        e = etat()
        self.assertEqual(
            (e["complet"], len(faits), len(set(faits)), db.execute("SELECT count(*) FROM ecriture").fetchone()[0]),
            (True, 4, 4, ecritures),
        )
        self.assertEqual(
            sorted(os.listdir(e["dossier"])),
            sorted([*set(faits), *[x for x in os.listdir(e["dossier"]) if x.endswith(".csv")]]),
        )
        self.assertEqual(sorted(set(faits)), ["appel1.pdf", "appel1_1.pdf", "appel1_2.pdf", "appel1_3.pdf"])
        # Renvoyer : rien n'est refait, sauf le fichier disparu.
        envois.creer_courriers(d | dict(copro="2"))
        self.assertEqual(len(faits), 4)
        os.rename(os.path.join(e["dossier"], faits[1]), os.path.join(dossier.name, "perdu.pdf"))
        envois.creer_courriers(d | dict(copro="2"))
        self.assertEqual(faits[4:], [faits[1]])
        self.assertTrue(etat()["complet"])
        # Créés avant la version 2.2.10 : ils gardent leur nom, et rien n'est refait.
        for avant_, nouveau in ((courriers.TOUS, "appel1.pdf"), ("Appel_1_1.pdf", "appel1_1.pdf")):
            os.rename(os.path.join(e["dossier"], nouveau), os.path.join(e["dossier"], avant_))
        n = len(faits)
        envois.creer_courriers(d)
        lot = catalogue.lot_de_documents(db, d)
        self.assertEqual(
            (len(faits), etat()["complet"], lot["tous"], lot["pieces"]["1"][0][0], lot["pieces"]["2"][0][0]),
            (n, True, courriers.TOUS, "Appel_1_1.pdf", "appel1_2.pdf"),
        )
        # Deux appels du même nom ne se mélangent pas.
        d2 = dict(genre="appel", id=budgets.post_appel(db, d0 | dict(date="2030-07-01"))["id"])
        db.commit()
        envois.creer_courriers(d2)
        self.assertNotEqual(etat(d2)["dossier"], e["dossier"])
        # Annuler met les fichiers de côté, et l'étape 2 redevient possible.
        saisies.post_supprimer_piece(
            db, dict(piece=db.execute("SELECT piece FROM appel WHERE id=?", (d["id"],)).fetchone()[0])
        )
        db.commit()
        self.assertFalse(os.path.exists(e["dossier"]))
        self.assertEqual(len([x for x in os.listdir(os.path.dirname(e["dossier"])) if "_annulé_" in x]), 1)
        # Répartition : jamais « projet », avant comme après la clôture, et les anciens envois restent connus.
        m.virement(db, "2030-05-01", "AC", "Facture", "616000", "400001", 900, 1)
        c = dict(genre="repartition", annee=2030)
        db.execute(
            "INSERT INTO envoi(date,document,coproprietaire,destinataires,objet,erreur) VALUES('2031-01-15 10:00','Projet de répartition 2030','1','a@exemple.invalid','x','')"
        )
        self.assertNotIn("projet", documents.repartition(db, 2030).lower())
        db.commit()
        self.assertRaises(m.Erreur, envois.creer_courriers, c)  # pas avant la clôture
        m.cloturer(db, 2030)
        db.commit()
        envois.creer_courriers(c)
        self.assertTrue(etat(c)["complet"])
        self.assertIn("Répartition des charges 2030", documents.repartition(db, 2030))
        exercices.post_annuler_cloture(db, dict(annee=2030))
        self.assertFalse(etat(c)["valide_le"])

    def test_courrier(self):

        db = self.db
        m.virement(db, "2030-01-01", "BQ", "Avance", "512100", "451", 9000)
        m.valider_appel(db, "2030-01-01", "budget", "Appel", "701001")
        texte = documents.appel(db, 1, "1")
        self.assertIn('<td>Solde précédent (trop perçu, à déduire)</td><td class="n">90,00</td>', texte)
        self.assertIn("Solde en votre faveur", texte)
        self.assertNotIn("Net à payer", texte)
        self.assertIn("Net à payer", documents.appel(db, 1, "2"))
        self.assertNotIn('class="bas"', texte)
        self.assertIn('<div class="face" style="padding-top:42mm"><div class="refs">', texte)
        db.execute("UPDATE ecriture SET debit=credit, credit=debit WHERE compte='451' AND credit=9000")
        self.assertIn(
            '<td>Solde précédent (restait dû, à ajouter)</td><td class="n">-90,00</td>', documents.appel(db, 1, "1")
        )
        self.assertLess(texte.index('class="lieu"'), texte.index("<h1 "))
        db.execute("INSERT INTO parametre VALUES('ordre','Le syndicat'),('iban','FR00'),('bic','XX')")
        self.assertIn(
            "<b>Règlement</b>&nbsp;&nbsp;&nbsp;Compte : Le syndicat<br>IBAN : FR00&nbsp;&nbsp;&nbsp;BIC : XX</p>",
            documents.appel(db, 1, "2"),
        )
        db.execute("INSERT OR REPLACE INTO parametre VALUES('adresse_haut','30')")
        self.assertIn(
            'style="padding-top:38mm"><div class="refs">', documents.appel(db, 1, "1")
        )  # adresse trop haute : les références restent sous l'expéditeur

    def test_courrier_d_appel_en_deux_cadres(self):

        db = self.db
        un_appel = (
            lambda date: documents.appel(
                db,
                m.valider_appel(
                    db, date, "budget", f"Appel de fonds sur budget 2030-{1 if date < '2030-07' else 2}", "701001"
                ),
                "1",
            )
            .replace("\u202f", " ")
            .replace("\xa0", " ")
        )
        page = un_appel("2030-01-01")
        self.assertEqual(
            (
                page.count('class="cadre-appel"'),
                page.count("<h2>Appel de fonds sur budget 2030-1</h2>"),
                page.count("fonds de travaux"),
            ),
            (1, 1, 0),
        )
        self.assertIn('pt">Période du 01/01/2030 au 30/06/2030</h1>', page)
        db.execute("INSERT INTO budget VALUES(2030,'105000',1,30000)")
        page = un_appel("2030-07-01")
        self.assertEqual(page.count('class="cadre-appel"'), 2)
        recap = page.split('class="recap"')[1]
        for texte in (
            '<td>Appel de fonds sur budget 2030-2</td><td class="n">33,34</td>',
            '<td>Appel fonds de travaux 2030-2</td><td class="n">100,00</td>',
            '<td>Total de l&#x27;appel</td><td class="n">133,34</td>',
        ):
            self.assertIn(texte, recap)
        self.assertEqual(
            {r[0] for r in db.execute("SELECT libelle FROM ecriture WHERE date='2030-07-01'")},
            {"Appel de fonds sur budget 2030-2", "Appel fonds de travaux 2030-2"},
        )
        # L'ensemble porte un nom clair dans les mails et les fichiers.

        lot = catalogue.lot_de_documents(db, dict(genre="appel", id=2))
        self.assertEqual(
            (lot["titre"], lot["nom"]),
            ("Appel de fonds 2030-2 (budget et fonds de travaux)", "Appel_de_fonds_2030-2_budget_et_fonds_de_travaux"),
        )
        self.assertEqual(
            catalogue.lot_de_documents(db, dict(genre="appel", id=1))["titre"], "Appel de fonds sur budget 2030-1"
        )
        self.assertEqual(m.titre_fonds("Appel d'été"), "Appel d'été, fonds de travaux")

    def test_solde_anterieur_en_debit_ou_credit(self):

        db = self.db
        m.virement(db, "2030-01-10", "AC", "Assurance", "616000", "400001", 9000, 1)
        page = documents.grand_livre(db, "2030-02-01", "2030-12-31")
        self.assertIn(
            '<td>Solde antérieur</td><td class="n">90,00</td><td class="n"></td><td class="n"></td><td class="n"></td>',
            page,
        )
        self.assertIn(
            '<td>Solde antérieur</td><td class="n"></td><td class="n">90,00</td><td class="n"></td><td class="n"></td>',
            page,
        )
        self.assertIn(
            '<td>Total</td><td class="n">0,00</td><td class="n">90,00</td><td class="n"></td><td class="n">90,00</td>',
            page,
        )
        self.assertIn(
            '<td>Solde antérieur</td><td class="n">90,00</td><td class="n"></td><td class="n">90,00</td><td class="n"></td>',
            documents.grand_livre(db, "2030-02-01", "2030-12-31", "616000"),
        )  # relevé d'un compte
        balance = documents.balance(db, "2030-12-31")
        self.assertIn('<tr class="general"><td colspan="2">Total général</td>', balance)
        self.assertIn(
            '<td>Total de la classe 6</td><td class="n">90,00</td><td class="n">0,00</td><td class="n">90,00</td><td class="n"></td>',
            balance,
        )
        self.assertIn(
            '<td>Total de la classe 4</td><td class="n">0,00</td><td class="n">90,00</td><td class="n"></td><td class="n">90,00</td>',
            balance,
        )

    def test_impression_eau_et_budget(self):
        """Le document de l'eau reprend au centime la répartition, et le budget imprimé a ses trois totaux à gauche."""

        db = self.db
        self.assertRaises(m.Erreur, documents.eau, db, 2030)
        m.virement(db, "2030-05-01", "AC", "Eau", m.reglage(db, "compte_eau"), "400001", 10001, 1)
        self._eau(db, 2030, [dict(lot=1, ancien=0, nouveau=10), dict(lot=2, ancien=5, nouveau=25)])
        ex = db.execute("SELECT * FROM exercice WHERE annee=2030").fetchone()
        r = m.repartition_eau(db, ex)
        self.assertEqual(
            (r["consommation"], sum(r["parts"].values()), sum(x["debit"] for x in r["factures"])), (30, 10001, 10001)
        )
        parts = {
            d["lot"]: d["montant"]
            for d in m.calculer_repartition(db, 2030)["detail"]
            if d["cle"] == m.CLE_EAU and "lot" in d
        }
        if parts:
            self.assertEqual(parts, r["parts"])
        html = documents.eau(db, 2030)
        self.assertIn("3,3337 €", html)
        self.assertNotIn("Les factures d'eau ont changé", html)
        m.virement(db, "2030-06-01", "AC", "Eau", m.reglage(db, "compte_eau"), "400001", 500, 1)
        self.assertIn("Les factures d'eau ont changé", documents.eau(db, 2030))
        db.execute("INSERT OR IGNORE INTO compte(numero,libelle) VALUES('105000','Fonds')")
        db.execute("INSERT OR REPLACE INTO budget VALUES(2030,'105000',1,7700)")
        html = documents.budget(db, 2030, True)
        for t in ("Total du budget", "Total du fonds de travaux", "Total à appeler (budget et fonds de travaux)"):
            self.assertIn(f'<td colspan="2">{t}</td>', html)
