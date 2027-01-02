"""Assemblées générales."""

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import metier as m
from web import catalogue
from web import fiches as api


class TestAssemblees(Copropriete):
    def test_majorites(self):
        from assemblee import adoptee

        for majorite, pour, contre, total, np, nt, attendu in (
            ("24", 10, 10, 100, 1, 9, False),
            ("24", 1, 0, 100, 1, 9, True),
            ("25", 500, 0, 1000, 5, 9, False),
            ("25", 501, 499, 1000, 1, 9, True),
            ("26", 666, 0, 999, 5, 9, True),
            ("26", 666, 0, 1000, 5, 9, False),
            ("26", 900, 0, 1000, 4, 8, False),
            ("unanimite", 999, 0, 1000, 8, 9, False),
            ("unanimite", 1000, 0, 1000, 9, 9, True),
        ):
            self.assertEqual(adoptee(majorite, pour, contre, total, np, nt), attendu, (majorite, pour))

    def test_dates_et_reperes_d_assemblee(self):
        import assemblee as ag

        self.assertEqual(
            (
                ag.limite_convocation("2030-06-30"),
                ag.limite_vote("2030-06-30"),
                ag.limite_notification("2030-01-31"),
                ag.limite_notification("2030-12-15"),
            ),
            ("2030-06-08", "2030-06-26", "2030-02-28", "2031-01-15"),
        )
        self.assertEqual(
            ag._annee_suivante(
                "Comptes 2030, arrêtés au 31/12/2030. Budget 2032 : 2 030 €, compte 102030, plafond 2030 €", 1
            ),
            "Comptes 2031, arrêtés au 31/12/2031. Budget 2033 : 2 030 €, compte 102030, plafond 2030 €",
        )
        self.assertEqual(
            [r["repere"] for r in ag.reperes([dict(sous=s) for s in (0, 0, 1, 1, 0)])], ["A", "B", "B.1", "B.2", "C"]
        )
        self.assertEqual(ag.reperes([dict(sous=0) for _ in range(28)])[27]["repere"], "AB")

    def test_points_classiques(self):
        """Les points cochés se rangent à leur place, sans doublon et sans toucher aux questions déjà écrites."""
        import assemblee as ag

        db = self.db
        a = ag.creer(db, dict(date="2030-06-30", cle=1, source="vide"))
        liste = lambda: {x["code"]: x for x in ag.points_classiques(db, 2029, ag.etat(db, a)["resolutions"])}
        titres = lambda: [r["titre"] for r in ag.etat(db, a)["resolutions"]]
        self.assertEqual({c for c, x in liste().items() if x["propose"]}, set(ag.HABITUEL))
        ag.ajouter_points(db, a, ["quitus", "president"])
        ag.enregistrer_resolution(db, None, a, dict(titre="Question libre", texte="x", majorite="24"))
        self.assertEqual(ag.ajouter_points(db, a, ["fonds", "budget", "comptes", "quitus", "entretien"]), 4)
        attendu = [
            "Désignation du président de séance",
            "Approbation des comptes de l'exercice 2029",
            "Quitus au syndic pour l'exercice 2029",
            "Budget prévisionnel de l'exercice 2031",
            "Fonds de travaux de l'exercice 2031",
            "Travaux d'entretien : …",
            "Question libre",
        ]
        self.assertEqual(titres(), attendu)
        self.assertTrue(
            liste()["budget"]["present"] and not liste()["entretien"]["present"]
        )  # plusieurs travaux possibles
        self.assertFalse(any(x["propose"] for x in liste().values()))
        self.assertRaises(m.Erreur, ag.ajouter_points, db, a, ["budget"])
        self.assertRaises(m.Erreur, ag.ajouter_points, db, a, ["inconnu"])
        self.assertEqual(
            [
                ag._modeles_de(t)
                for t in ("Budget prévisionnel et fonds de travaux 2031", "Vérification des comptes", "Autre")
            ],
            [["budget", "fonds"], ["comptes"], []],
        )
        # Un vote par membre du conseil noté au carnet, juste après la question
        db.execute("INSERT INTO carnet(rubrique,objet) VALUES('Conseil syndical',?)", (ag.personnes(db)[0],))
        ag.ajouter_points(db, a, ["conseil", "syndic"])
        i = titres().index("Désignation du syndic")
        self.assertEqual(
            titres()[i + 1 : i + 3], ["Élection des membres du conseil syndical", ag.CANDIDAT + ag.personnes(db)[0]]
        )
        self.assertEqual(titres()[i - 1], attendu[2])

    def test_assemblee(self):
        """De la convocation au procès-verbal : voix, pouvoirs, vote par correspondance, amendement et second vote."""
        import assemblee as ag
        import documents_ag as doc

        db = self.db
        for lot, v in ((1, 400), (2, 340), (3, 160)):
            db.execute("UPDATE tantieme SET valeur=? WHERE lot=? AND cle=1", (v, lot))
        for i, v in ((4, 60), (5, 40)):
            db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", (f"45{i}", "x"))
            db.execute(
                "INSERT INTO coproprietaire(numero,nom,compte,syndicat) VALUES(?,?,?,?)",
                (str(i), f"C{i}", f"45{i}", i == 5),
            )
            db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(?,?)", (i, str(i)))
            db.execute("INSERT INTO tantieme VALUES(?,1,?)", (i, v))
        db.execute("INSERT INTO parametre VALUES('ag_syndic','4'),('ville','X')")
        a = ag.creer(db, dict(date="2030-06-30", heure="19:00", cle="1", annee=2028, lieu="Salle <b>"))
        e = ag.etat(db, a)
        self.assertEqual("".join(r["repere"] for r in e["resolutions"]), "ABCDEFGHIJK")
        self.assertIn("200,00", e["resolutions"][9]["texte"].replace("200 €", "200,00"))  # budget 2030 repris
        self.assertEqual((e["total"], len(e["participants"]), e["sans_voix"]), (960, 4, [5]))
        self.assertTrue(
            all(t["en_attente"] for r in e["resolutions"] for t in r["resultats"])
        )  # présences pas encore notées
        for x in e["resolutions"]:
            ag.supprimer_resolution(db, x["id"])
        nouvelle = lambda **v: ag.enregistrer_resolution(db, None, a, dict(texte="Texte", majorite="24") | v)
        r24, r25, r26 = (
            nouvelle(titre="Délégation"),
            nouvelle(titre="Conseil", majorite="25"),
            nouvelle(titre="Règlement", majorite="26"),
        )
        nouvelle(titre="Compte rendu", majorite="sans", texte="")
        # Pouvoirs et date de réception
        for num, v in (
            ("1", dict(mode="represente", mandataire="4")),
            ("1", dict(mode="represente")),
            ("1", dict(mode="represente", mandataire="1")),
            ("3", dict(mode="correspondance", recu_le="2030-06-27")),
            ("5", dict(mode="present")),
        ):
            self.assertRaises(m.Erreur, ag.noter_presence, db, a, num, v)
        ag.noter_presence(db, a, "2", dict(mode="present"))
        ag.noter_presence(db, a, "3", dict(mode="correspondance", recu_le="2030-06-26"))
        resultat = lambda r: next(x["resultats"] for x in ag.etat(db, a)["resolutions"] if x["id"] == r)
        self.assertEqual(resultat(r24)[0]["manquants"], ["2", "3"])
        self.assertRaises(m.Erreur, ag.terminer, db, a)
        self.assertRaises(m.Erreur, ag.voter, db, r24, 1, {"1": "pour"})  # absent
        self.assertRaises(m.Erreur, ag.voter, db, r24, 2, {"2": "pour"})  # second vote non ouvert
        for r in (r24, r25, r26):
            ag.voter(db, r, 1, {"2": "pour", "3": "pour"})
        self.assertTrue(resultat(r24)[0]["adoptee"] and resultat(r25)[0]["adoptee"])  # 500 voix sur 960
        self.assertEqual((resultat(r26)[0]["adoptee"], resultat(r26)[0]["second_possible"]), (False, True))
        self.assertTrue(
            any("article 25" in p for p in ag.etat(db, a)["points"])
        )  # une délégation à la majorité de l'article 24
        # Amendement : le vote favorable par correspondance ne compte plus, la majorité de l'article 25 est perdue
        ag.enregistrer_resolution(db, r25, None, dict(texte_adopte="Texte amendé", second=1))
        premier, second = resultat(r25)
        self.assertEqual(
            (premier["voix"]["pour"], premier["voix"]["defaillant"], premier["adoptee"], premier["second_possible"]),
            (340, 160, False, True),
        )
        self.assertEqual((second["majorite"], second["manquants"]), ("24", ["2"]))
        ag.voter(db, r25, 2, {"2": "pour"})
        self.assertTrue(resultat(r25)[1]["adoptee"])
        # Second vote de l'article 26-1 : le vote par correspondance n'est repris que s'il l'a prévu
        ag.enregistrer_resolution(db, r26, None, dict(second=1))
        ag.voter(db, r26, 2, {"2": "pour"})
        self.assertFalse(resultat(r26)[1]["adoptee"])
        ag.noter_presence(db, a, "3", dict(second_vote=True))
        self.assertTrue(resultat(r26)[1]["adoptee"])
        ag.modifier(db, a, dict(president="C2", secretaire="C4", ouverture="19:05", cloture="21:00"))
        for nom in ("convocation", "pouvoir", "vote"):
            self.assertIn("C1", getattr(doc, nom)(db, a, "1"))
            self.assertRaises(m.Erreur, getattr(doc, nom), db, a, "5")
        self.assertIn("mercredi 26 juin 2030", doc.convocation(db, a))
        self.assertNotIn("<b>Salle", doc.convocation(db, a).replace("&lt;b&gt;", ""))
        self.assertRaises(m.Erreur, catalogue.lot_de_documents, db, dict(genre="pv", id=a))
        ag.terminer(db, a)
        self.assertRaises(m.Erreur, ag.voter, db, r24, 1, {"2": "contre"})
        # Une vente ou un changement de nom ultérieur ne change pas le procès-verbal
        pv = doc.pv(db, a)
        m.vendre_lot(db, 1, "2", "2030-06-15")
        db.execute("UPDATE coproprietaire SET nom='Autre' WHERE numero='3'")
        self.assertEqual(doc.pv(db, a), pv)
        for texte in (
            "L'an deux mille trente,<br>le trente juin à dix-neuf heures cinq,",
            "C3 (160)",
            "second vote",
            "formulaire reçu le 26/06/2030",
            "est levée à 21 heures",
            "Étaient absents",
        ):
            self.assertIn(texte, pv)
        lot = catalogue.lot_de_documents(db, dict(genre="pv", id=a))
        self.assertEqual(
            (lot["nums"], [p[1] for p in lot["pieces"]["1"]]), (["1", "2", "3", "4"], ["notification", "pv"])
        )
        # Le nom et la qualité du syndic, saisis dans le carnet d'entretien, ne sortent que dans ce carnet.
        db.execute("INSERT OR REPLACE INTO parametre VALUES('carnet_syndic_nom','NOMDUSYNDIC')")
        db.execute("INSERT OR REPLACE INTO parametre VALUES('carnet_syndic_qualite','QUALITEDUSYNDIC')")
        page = lambda nom, **q: catalogue.document(db, nom, {k: str(v) for k, v in q.items()})
        for html in (
            *(page(nom, id=a) for nom in ("convocation", "pouvoir", "vote", "notification", "presence", "pv")),
            *(page("annexe", annee=2030, numero=n) for n in range(1, 6)),
        ):
            self.assertNotRegex(html, "NOMDUSYNDIC|QUALITEDUSYNDIC")
        self.assertIn('<p class="signature">Le syndic</p>', page("convocation", id=a))
        self.assertRegex(page("carnet"), "NOMDUSYNDIC")
        # L'ordre du jour se reprend l'année suivante, avec le texte adopté
        b = ag.creer(db, dict(date="2031-06-30", cle=1, annee=2029, source=str(a)))
        self.assertEqual([r["texte"] for r in ag.etat(db, b)["resolutions"]], ["Texte", "Texte amendé", "Texte", ""])
        ag.rouvrir(db, a)
        self.assertEqual(
            next(p["voix"] for p in ag.etat(db, a)["participants"] if p["numero"] == "2"), 220
        )  # majoritaire : ramené à la somme des autres
        ag.supprimer(db, a)
        self.assertEqual(
            db.execute("SELECT (SELECT count(*) FROM vote), (SELECT count(*) FROM assemblee_presence)").fetchone()[:],
            (0, 0),
        )

    def test_candidats_au_conseil(self):
        """Le nom d'un candidat est celui de sa fiche, pas celui du carnet d'entretien."""
        import assemblee as ag

        db = self.db
        ajouter = lambda **v: api.post_fiche(db, dict(table="coproprietaire", valeurs=v))["id"]
        numero = ajouter(nom="LEFÈVRE Anne", nom2="ROCHE Paul")
        ajouter(nom="PETIT Jean")
        ajouter(nom="PETIT Louis")
        for objet in ("Mme Lefevre Anne", "M. Petit", "M. INCONNU Marc"):  # deux PETIT : rien n'est proposé
            db.execute("INSERT INTO carnet(rubrique,objet) VALUES('Conseil syndical',?)", (objet,))
        a = ag.creer(db, dict(date="2030-06-30", cle=1, source="habituel"))
        titres = [r["titre"] for r in ag.etat(db, a)["resolutions"]]
        self.assertEqual([t for t in titres if t.startswith("Élection de ")], ["Élection de LEFÈVRE Anne"])
        # Un couple compte pour deux personnes ; les questions reprises prennent aussi le nom de la fiche.
        self.assertTrue({"LEFÈVRE Anne", "ROCHE Paul"} <= set(ag.personnes(db)))
        db.execute(
            "UPDATE resolution SET titre='Élection de M. Roche', texte='Élit M. Roche.' WHERE titre LIKE 'Élection de LEF%'"
        )
        b = ag.creer(db, dict(date="2031-06-30", cle=1, source=str(a)))
        self.assertIn(
            ("Élection de ROCHE Paul", "Élit ROCHE Paul."),
            [(r["titre"], r["texte"]) for r in ag.etat(db, b)["resolutions"]],
        )
        # Le compte suit la fiche, même quand seul le second nom change.
        api.post_fiche(db, dict(table="coproprietaire", id=numero, valeurs=dict(nom2="MARCHAND Paul")))
        libelle = "SELECT libelle FROM compte WHERE numero=(SELECT compte FROM coproprietaire WHERE numero=?)"
        self.assertEqual(db.execute(libelle, (numero,)).fetchone()[0], "LEFÈVRE Anne et MARCHAND Paul")

    def test_plus_de_trois_pouvoirs(self):
        import assemblee as ag

        db = self.db
        for i in range(4, 40):
            db.execute("INSERT INTO compte(numero,libelle) VALUES(?,'x')", (f"45{i}",))
            db.execute("INSERT INTO coproprietaire(numero,nom,compte) VALUES(?,?,?)", (str(i), f"C{i}", f"45{i}"))
            db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(?,?)", (i, str(i)))
            db.execute("INSERT INTO tantieme VALUES(?,1,?)", (i, 10))
        a = ag.creer(db, dict(date="2030-06-30", cle=1, source="vide"))
        for i in range(4, 17):  # total 1359 voix : 13 pouvoirs de 10 voix restent sous 10 %
            ag.noter_presence(db, a, str(i), dict(mode="represente", mandataire_nom="Mme Tiers"))
        self.assertRaises(m.Erreur, ag.noter_presence, db, a, "17", dict(mode="represente", mandataire_nom="mme tiers"))
        for i in (18, 19):
            ag.noter_presence(db, a, str(i), dict(mode="represente", mandataire="1"))
        ag.noter_presence(db, a, "20", dict(mode="represente", mandataire="1"))  # trois pouvoirs, sans limite de voix
        self.assertRaises(m.Erreur, ag.noter_presence, db, a, "21", dict(mode="represente", mandataire="1"))
