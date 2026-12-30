"""Annexes comptables 1 à 5, et contrôles entre elles."""

import html as balises
import re

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import annexes
import metier as m


class TestAnnexes(Copropriete):
    def _passer(self, date, journal, *mouvements):
        """mouvements : (compte, contrepartie, clé, montant au débit, ou au crédit si négatif)."""
        for c in {x[0] for x in mouvements}:
            self.db.execute("INSERT OR IGNORE INTO compte(numero,libelle) VALUES(?,?)", (c, c))
        m.passer(
            self.db,
            date,
            journal,
            [
                dict(compte=c, contrepartie=x, cle=k, debit=max(v, 0), credit=max(-v, 0), libelle="Essai")
                for c, x, k, v in mouvements
            ],
        )

    def _annee(self):
        """Budget appelé à 200 €, assurance de 150 €, remise de 10 €."""
        self._passer(
            "2030-01-01",
            "AP",
            *((f"45{i}", "701001", 0, v) for i, v in ((1, 6667), (2, 6667), (3, 6666))),
            ("701001", "", 1, -20000),
        )
        self._passer("2030-03-01", "BQ", ("616000", "512100", 1, 15000), ("512100", "616000", 0, -15000))
        self._passer("2030-04-01", "BQ", ("512100", "714000", 0, 1000), ("714000", "512100", 1, -1000))

    def _lignes(self, numero, **x):
        """{intitulé: [montants]} d'une annexe imprimée."""
        html = annexes.annexe(self.db, numero, 2030, **x)
        res = {}
        for ligne in re.findall(r"<tr.*?</tr>", html):
            cellules = [balises.unescape(re.sub("<[^>]+>", "", c)) for c in re.findall(r"<td.*?</td>", ligne)]
            texte = [
                c
                for c in cellules
                if c and not re.fullmatch(r"-?[\d ]+,\d\d", c.replace("\u202f", " ").replace("\xa0", " "))
            ]
            res[" ".join(texte)] = [c for c in cellules if c and c not in texte]
        return res, html

    def test_sans_travaux(self):
        self._annee()
        self.assertTrue(any("clôturez" in x for _, x in annexes.controles(self.db, 2030)))
        m.cloturer(self.db, 2030)
        self.assertEqual(annexes.controles(self.db, 2030), [])
        a1, _ = self._lignes(1)
        totaux = a1["Total général (I) + (II) Total général (I) + (II)"]
        self.assertEqual(totaux[1], totaux[3])
        self.assertEqual(totaux[1], "0,00")  # banque à -140 €, et 140 € dus par les copropriétaires
        a2, _ = self._lignes(2)
        self.assertEqual([a2["Total I Total I"][k] for k in (2, 7)], ["210,00", "210,00"])
        # L'excédent de 60 € est du côté des charges, sans rien en face.
        self.assertEqual(
            a2["Solde (excédent sur opérations courantes) Solde (insuffisance sur opérations courantes)"], ["60,00"]
        )
        a3, _ = self._lignes(3)
        self.assertEqual(a3["Total des charges nettes"][2], "140,00")
        self.assertEqual(a3["Provisions des copropriétaires"][1:3], ["200,00", "200,00"])
        self.assertEqual(
            a3["Solde : excédent, ou insuffisance si négatif, affecté aux copropriétaires"][2],
            "60,00",
        )
        a4, html4 = self._lignes(4)
        self.assertEqual(html4.count("Néant"), 2)
        a5, html5 = self._lignes(5)
        self.assertIn("Néant", a5)
        self.assertIn('class="alerte ecran"', html5)
        self.assertNotIn("Néant", self._lignes(5, vide=True)[1])

    def test_travaux(self):
        self._annee()
        self.db.execute("INSERT INTO compte(numero,libelle) VALUES('671000','Travaux')")
        self.db.execute("INSERT INTO budget VALUES(2030,'671000',1,50000)")
        self._passer("2030-05-01", "BQ", ("671000", "512100", 1, 45000), ("512100", "671000", 0, -45000))
        self._passer("2030-05-01", "OD", ("105000", "705000", 0, 30000), ("705000", "105000", 1, -30000))
        self._passer("2030-05-02", "BQ", ("678000", "512100", 1, 500), ("512100", "678000", 0, -500))
        a4, _ = self._lignes(4)
        self.assertEqual(a4["Total des travaux de l'article 14-2"], ["500,00", "450,00", "300,00", "-150,00"])
        self.assertEqual(a4["Total des opérations exceptionnelles"], ["0,00", "5,00", "0,00", "-5,00"])
        a2, _ = self._lignes(2)
        self.assertEqual([a2["Total II Total II"][k] for k in (2, 7)], ["455,00", "455,00"])
        # Des sommes appelées pour des travaux non terminés : l'annexe 5 ne peut pas dire « Néant ».
        self._passer("2030-06-01", "OD", ("451", "120000", 0, 7000), ("120000", "451", 0, -7000))
        self.assertTrue(any("70,00 €" in x for n, x in annexes.controles(self.db, 2030) if 5 in n))
        self.assertNotIn("Néant", self._lignes(5)[1])

    def test_ecarts(self):
        self._annee()
        self._passer("2030-07-01", "BQ", ("616000", "512100", 0, 300), ("512100", "616000", 0, -300))
        self.db.execute(
            "INSERT INTO ecriture(date,journal,libelle,compte,debit) VALUES('2030-08-01','OD','Boiteuse','472000',12)"
        )
        textes = " ".join(x for _, x in annexes.controles(self.db, 2030))
        self.assertIn("3,00 € n'ont pas de clé", textes)
        self.assertIn("écart de 0,12 €", textes)

    def test_cotisation_en_charge(self):
        """Une ancienne cotisation au fonds de travaux passée en charge est expliquée, sans rien affirmer de trop."""
        self._passer("2030-12-31", "OD", ("671000", "105000", 1, 9000), ("105000", "671000", 0, -9000))
        note = self._lignes(4)[1]
        self.assertIn("En 2030, la cotisation de 90,00 € au fonds de travaux", note)
        self.assertNotIn("appels de fonds sur budget.", note)
        self.assertNotIn("Depuis 2031", note)
        # Appelée avec le budget cette année-là, puis directement au fonds l'année suivante.
        self._passer("2030-01-01", "AP", ("451", "701001", 0, 29000), ("701001", "", 1, -29000))
        self.db.execute("INSERT INTO exercice VALUES(2031,'2031-01-01','2031-12-31',NULL)")
        self._passer("2031-01-01", "AP", ("451", "105000", 0, 9000), ("105000", "", 1, -9000))
        note = annexes.annexe(self.db, 2, 2031)
        for texte in ("et dans les appels de fonds sur budget.", "Depuis 2031,", "ni le solde des copropriétaires."):
            self.assertIn(texte, note)
