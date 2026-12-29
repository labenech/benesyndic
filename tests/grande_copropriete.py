"""Mesure la vitesse de l'application sur une grande copropriété entièrement inventée.

    python tests/grande_copropriete.py              crée la base fictive, lance l'application et chronomètre ses pages
    python tests/grande_copropriete.py --app DOSSIER   mesure une autre version, avec la même base
    python tests/grande_copropriete.py --base FICHIER  garde la base dans ce fichier, ou la reprend si elle existe

300 copropriétaires, 20 exercices et environ 200 000 lignes d'écritures. Rien n'est lu ni écrit dans vos données.
"""

import argparse
import json
import os
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
COPROPRIETAIRES, EXERCICES, CLES = 300, 20, 4
FACTURES_PAR_MOIS = 120
CHARGES = ("602000", "604000", "611000", "614000", "615000", "616000", "621100", "623000")


class Comptable:
    """Écrit directement en base, en gros : passer par les saisies de l'application prendrait des heures."""

    def __init__(self, db):
        self.db = db
        self.piece = 0
        self.mouvements = []

    def passer(self, date, journal, *lignes):
        self.piece += 1
        for compte, contrepartie, cle, montant, libelle in lignes:
            self.mouvements.append(
                (self.piece, date, journal, libelle, compte, contrepartie, cle, max(montant, 0), max(-montant, 0))
            )

    def ecrire(self):
        self.db.executemany(
            "INSERT INTO ecriture(piece,date,journal,libelle,compte,contrepartie,cle,debit,credit) VALUES(?,?,?,?,?,?,?,?,?)",
            self.mouvements,
        )
        self.mouvements = []


def creer_base(chemin, app):
    """Crée la base fictive avec le code de l'application, puis la remplit."""
    sys.path.insert(0, app)
    import creation

    premiere = int(time.strftime("%Y")) - EXERCICES + 1
    cles = ["Bâtiment A", "Bâtiment B", "Ascenseur"]
    creation.creer(
        dict(
            debut=f"{premiere}-01-01",
            immeuble="Grande Résidence Exemple",
            immeuble_adresse="1 rue Imaginaire",
            syndicat="Syndicat exemple",
            adresse="1 rue Imaginaire",
            cp="99999",
            ville="VILLE EXEMPLE",
            email="syndic@exemple.invalid",
            mois=[1, 4, 7, 10],
            cles=cles,
            banques=["Compte courant", "Livret"],
        ),
        chemin,
    )
    hasard = random.Random(2026)
    db = sqlite3.connect(chemin)
    copros = [str(30000 + i) for i in range(1, COPROPRIETAIRES + 1)]
    db.executemany("INSERT INTO compte(numero,libelle) VALUES(?,?)", [("45" + c, f"FICTIF Numéro {c}") for c in copros])
    db.executemany(
        "INSERT INTO coproprietaire(numero,nom,adresse1,cp,ville,compte,entree) VALUES(?,?,'1 rue Imaginaire','99999','VILLE EXEMPLE',?,'2000-01-01')",
        [(c, f"FICTIF Numéro {c}", "45" + c) for c in copros],
    )
    db.executemany("INSERT INTO lot(numero,coproprietaire,type) VALUES(?,?,'Logement')", list(enumerate(copros, 1)))
    db.executemany(
        "INSERT INTO tantieme VALUES(?,?,10)",
        [(lot, cle) for lot in range(1, len(copros) + 1) for cle in range(1, CLES + 1)],
    )
    fournisseurs = [f"40{i:04d}" for i in range(1, 41)]
    db.executemany(
        "INSERT INTO compte(numero,libelle) VALUES(?,?)", [(f, f"Fournisseur fictif {f[2:]}") for f in fournisseurs]
    )
    db.executemany(
        "INSERT INTO fournisseur(numero,nom,compte) VALUES(?,?,?)",
        [(f[2:], f"Fournisseur fictif {f[2:]}", f) for f in fournisseurs],
    )

    comptable = Comptable(db)
    banque = []
    for annee in range(premiere, premiere + EXERCICES):
        _remplir_annee(db, comptable, hasard, annee, premiere, copros, fournisseurs, banque)
    comptable.ecrire()
    _remplir_releves(db, premiere)
    db.commit()
    db.close()


def _remplir_annee(db, comptable, hasard, annee, premiere, copros, fournisseurs, banque):
    part = 9000  # centimes par copropriétaire, par clé et par trimestre
    db.executemany(
        "INSERT INTO budget VALUES(?,?,?,?)",
        [(annee, "616000" if cle == 1 else "611000", cle, part * 4 * len(copros)) for cle in range(1, CLES + 1)],
    )
    if annee > premiere:
        db.execute("INSERT INTO exercice VALUES(?,?,?,NULL)", (annee, f"{annee}-01-01", f"{annee}-12-31"))
        db.executemany(
            "INSERT INTO echeance VALUES(?,?,?)", [(annee, m, 25 if m in (1, 4, 7, 10) else 0) for m in range(1, 13)]
        )
    for rang, mois in enumerate((1, 4, 7, 10), 1):
        date, libelle = f"{annee}-{mois:02d}-01", f"Appel de fonds {annee}-{rang}"
        comptable.passer(
            date,
            "AP",
            *[("45" + c, "701001", 0, part * CLES, libelle) for c in copros],
            *[("701001", "", cle, -part * len(copros), libelle) for cle in range(1, CLES + 1)],
        )
        appel = db.execute(
            "INSERT INTO appel(piece,date,fin,nature,libelle,compte_credit,edite_le) VALUES(?,?,?,'budget',?,'701001',?)",
            (comptable.piece, date, f"{annee}-{mois + 2:02d}-{30 if mois in (4, 7) else 31}", libelle, date),
        ).lastrowid
        db.executemany(
            "INSERT INTO appel_ligne VALUES(?,?,?,?,?,?,?,?,'701001')",
            [
                (appel, lot, c, cle, part * len(copros), 10 * len(copros), 10, part)
                for cle in range(1, CLES + 1)
                for lot, c in enumerate(copros, 1)
            ],
        )
        for c in copros:
            if hasard.random() < 0.97:
                jour = f"{annee}-{mois:02d}-{hasard.randint(2, 28):02d}"
                comptable.passer(
                    jour,
                    "B1",
                    ("512100", "45" + c, 0, part * CLES, f"Règlement {c}"),
                    ("45" + c, "512100", 0, -part * CLES, f"Règlement {c}"),
                )
    for mois in range(1, 13):
        for _ in range(FACTURES_PAR_MOIS):
            f, charge, cle, montant = (
                hasard.choice(fournisseurs),
                hasard.choice(CHARGES),
                hasard.randint(1, CLES),
                hasard.randint(2000, 150000),
            )
            jour = hasard.randint(1, 20)
            comptable.passer(
                f"{annee}-{mois:02d}-{jour:02d}",
                "AC",
                (charge, f, cle, montant, "Facture fictive"),
                (f, charge, 0, -montant, "Facture fictive"),
            )
            comptable.passer(
                f"{annee}-{mois:02d}-{jour + 5:02d}",
                "B1",
                (f, "512100", 0, montant, "Paiement fictif"),
                ("512100", f, 0, -montant, "Paiement fictif"),
            )


def _remplir_releves(db, premiere):
    """Un relevé bancaire par mois. Une opération sur cent reste sans écriture en face."""
    solde = 0
    for annee in range(premiere, premiere + EXERCICES):
        for mois in range(1, 13):
            debut, fin = (
                f"{annee}-{mois:02d}-01",
                f"{annee}-{mois:02d}-{28 if mois == 2 else 30 if mois in (4, 6, 9, 11) else 31}",
            )
            ops = db.execute(
                "SELECT id, date, libelle, debit-credit FROM ecriture WHERE compte='512100' AND date BETWEEN ? AND ? ORDER BY date, id",
                (debut, fin),
            ).fetchall()
            releve = db.execute(
                "INSERT INTO releve(compte,debut,fin,solde_avant,solde_apres,fichier,lu_le) VALUES('512100',?,?,?,?,'fictif','')",
                (debut, fin, solde, solde + sum(o[3] for o in ops)),
            ).lastrowid
            solde += sum(o[3] for o in ops)
            for ecriture, date, libelle, montant in ops:
                ligne = db.execute(
                    "INSERT INTO releve_ligne(releve,date,libelle,montant) VALUES(?,?,?,?)",
                    (releve, date, "VIR " + libelle, montant),
                ).lastrowid
                if ecriture % 100:
                    db.execute("INSERT INTO releve_lien VALUES(?,?)", (ligne, ecriture))


def cloturer(chemin, app, garder=2):
    """Clôture les anciens exercices avec les règles de l'application."""
    import base
    import metier

    db = base.ouvrir(chemin)
    for (annee,) in db.execute("SELECT annee FROM exercice ORDER BY annee").fetchall()[:-garder]:
        db.execute("BEGIN")
        metier.cloturer(db, annee)
        db.execute("COMMIT")
    db.close()


def pages(base_):
    """Ce que chaque page demande au serveur."""
    db = sqlite3.connect(base_)
    ouvert = db.execute("SELECT min(annee) FROM exercice WHERE cloture_le IS NULL").fetchone()[0]
    db.close()
    debut, fin = f"{ouvert}-01-01", f"{ouvert}-12-31"
    return {
        "Ouverture de l'application": "api/etat",
        "Impayés et relances": "api/impayes",
        "Rapprochement bancaire": "api/releves?compte=512100",
        "Rapprochement bancaire, tout": "api/releves?compte=512100&tout=1",
        "Liste du contrôle des exercices": "api/controles",
        "Contrôle d'un exercice": f"api/controle?annee={ouvert}",
        "Balance générale": f"api/balance?date={fin}",
        "Grand livre d'une année": f"api/grand-livre?debut={debut}&fin={fin}",
        "Relevé des dépenses": f"api/depenses?annee={ouvert}",
        "Répartition et clôture": f"api/repartition?annee={ouvert}",
        "Appels de fonds": "api/appels",
        "Document : répartition": f"doc/repartition?annee={ouvert}",
        "Document : grand livre": f"doc/grand-livre?debut={debut}&fin={fin}",
    }


def mesurer(app, base_, port=8799, essais=3):
    """Lance l'application sur une copie de la base et chronomètre chaque demande. Renvoie {page: secondes}."""
    dossier = tempfile.mkdtemp(prefix="benesyndic_mesures_")
    copropriete = os.path.join(dossier, "coproprietes", "1")
    os.makedirs(copropriete)
    shutil.copy(base_, os.path.join(copropriete, "syndic.sqlite"))
    env = dict(os.environ, SYNDIC_PORT=str(port), SYNDIC_DONNEES=dossier)
    serveur = subprocess.Popen(
        [sys.executable, "-B", os.path.join(app, "serveur.py"), "--sans-navigateur"], env=env, stdout=subprocess.DEVNULL
    )
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    adresse = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(300):
            try:
                version = json.load(direct.open(adresse + "api/ping", timeout=60))["version"]
                break
            except OSError:
                time.sleep(0.2)
        res = {}
        for nom, chemin in pages(base_).items():
            durees = []
            for _ in range(essais):
                debut = time.perf_counter()
                direct.open(f"{adresse}c/1/{chemin}", timeout=600).read()
                durees.append(time.perf_counter() - debut)
            res[nom] = statistics.median(durees)
        return version, res
    finally:
        serveur.terminate()
        serveur.wait()
        shutil.rmtree(dossier, ignore_errors=True)


def main():
    p = argparse.ArgumentParser(description="Mesure la vitesse de BénéSyndic sur une grande copropriété inventée.")
    p.add_argument("--app", default=os.path.join(os.path.dirname(ICI), "app"))
    p.add_argument("--base")
    a = p.parse_args()
    chemin = a.base or os.path.join(tempfile.mkdtemp(prefix="benesyndic_"), "grande.sqlite")
    if not os.path.exists(chemin):
        print("Création de la copropriété fictive…")
        creer_base(chemin, a.app)
        cloturer(chemin, a.app)
    db = sqlite3.connect(chemin)
    print(
        f"{db.execute('SELECT count(*) FROM ecriture').fetchone()[0]} lignes d'écritures, {db.execute('SELECT count(*) FROM coproprietaire').fetchone()[0]} copropriétaires"
    )
    db.close()
    version, res = mesurer(a.app, chemin)
    print(f"Version {version}")
    for nom, duree in res.items():
        print(f"  {nom:<34}{duree:7.2f} s")


if __name__ == "__main__":
    main()
