"""Création d'une copropriété sans reprise d'un ancien logiciel, et copropriété fictive pour essayer."""

import datetime
import os

import base
import metier as m
from metier import Erreur

# Plan comptable des copropriétés (arrêté du 14 mars 2005), avec les subdivisions courantes.
# Le second nombre est la part récupérable sur un locataire, modifiable dans Réglages.
PLAN = """102000 Provisions pour travaux décidés
103100 Avances de trésorerie
103200 Avances pour travaux
103300 Autres avances
105000 Fonds de travaux
120000 Solde en attente sur travaux et opérations exceptionnelles
131000 Subventions accordées en instance de versement
421000 Rémunérations dues
431000 Sécurité sociale
432000 Autres organismes sociaux
441000 État et autres organismes, subventions à recevoir
442000 État, impôts et versements assimilés
443000 Collectivités territoriales, aides
461000 Débiteurs divers
462000 Créditeurs divers
471000 Compte en attente d'imputation débiteur
472000 Compte en attente d'imputation créditeur
486000 Charges payées d'avance
487000 Produits encaissés d'avance
491000 Dépréciation des comptes de copropriétaires
501000 Compte à terme
530000 Caisse
601000 Eau|100
601001 Eau selon les compteurs individuels|100
602000 Électricité|100
603000 Chauffage, énergie et combustibles|100
604000 Achats de produits d'entretien et petits équipements|100
605000 Matériel
606000 Fournitures
611000 Nettoyage des locaux|100
612000 Locations immobilières
613000 Locations mobilières
614000 Contrats de maintenance
615000 Entretien et petites réparations
616000 Primes d'assurances
621100 Rémunération du syndic
621200 Débours
621300 Frais postaux
622100 Honoraires sur travaux
622200 Prestations particulières
622300 Autres honoraires
623000 Rémunérations de tiers intervenants
624000 Frais du conseil syndical
632000 Taxe de balayage
633000 Taxe foncière
634000 Autres impôts et taxes
641000 Salaires
642000 Charges sociales
643000 Taxe sur les salaires
644000 Autres frais de personnel
661000 Remboursement d'annuités d'emprunt
662000 Autres charges financières et agios
671000 Travaux décidés par l'assemblée générale
672000 Travaux urgents
673000 Études techniques, diagnostic, consultation
677000 Pertes sur créances irrécouvrables
678000 Charges exceptionnelles
681000 Dotations aux dépréciations sur créances douteuses
701001 Appels de fonds sur budget
702000 Provisions sur travaux
703000 Avances
704000 Remboursements d'annuités d'emprunts
705000 Affectation du fonds de travaux
711000 Subventions
712000 Emprunts
713000 Indemnités d'assurances
714000 Produits divers
716000 Produits financiers
718000 Produits exceptionnels
781000 Reprises de dépréciations sur créances douteuses"""
JOURNAUX = {
    "AC": "Achats",
    "AN": "À nouveau",
    "AP": "Appels de fonds",
    "OD": "Opérations diverses",
    "RP": "Répartition des charges",
}
TEXTES = dict(
    texte_appel="", texte_repartition="", texte_relance="Sauf erreur de notre part, les sommes suivantes restent dues."
)
ADRESSES = ("immeuble", "immeuble_adresse", "syndicat", "adresse", "cp", "ville", "email", "iban", "bic", "ordre")


def ajouter_banque(db, libelle):
    """Crée un compte bancaire (512) et son journal."""
    libelle = libelle.strip()
    if not libelle:
        raise Erreur("Le nom du compte bancaire est obligatoire.")
    pris = {r[0] for r in db.execute("SELECT numero FROM compte")}
    numero = next(n for n in (f"{x}" for x in range(512100, 512999, 10)) if n not in pris)
    codes = {r[0] for r in db.execute("SELECT code FROM journal")}
    code = next(c for c in (f"B{i}" for i in range(1, 100)) if c not in codes)
    db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", (numero, libelle))
    db.execute("INSERT INTO journal VALUES(?,?,?)", (code, libelle, numero))
    return numero


def activer_eau(db, lots):
    """Déclare les lots équipés d'un compteur d'eau individuel. Une liste vide désactive les relevés."""
    connus = {r[0] for r in db.execute("SELECT numero FROM lot")}
    if not set(lots) <= connus:
        raise Erreur("Lot inconnu.")
    db.execute("INSERT OR IGNORE INTO cle(id,libelle) VALUES(?,'Consommation réelle d''eau')", (m.CLE_EAU,))
    db.execute(
        "INSERT OR IGNORE INTO compte(numero,libelle,recuperable) VALUES(?,'Eau selon les compteurs individuels',100)",
        (m.reglage(db, "compte_eau_indiv"),),
    )
    db.execute(
        "DELETE FROM tantieme WHERE cle=? AND lot NOT IN (SELECT value FROM json_each(?))", (m.CLE_EAU, str(list(lots)))
    )
    db.execute("DELETE FROM index_eau WHERE lot NOT IN (SELECT value FROM json_each(?))", (str(list(lots)),))
    for n in lots:
        db.execute("INSERT OR IGNORE INTO tantieme VALUES(?,?,1)", (n, m.CLE_EAU))
    # La page reste visible même si la liste est vidée.
    db.execute("INSERT OR REPLACE INTO parametre VALUES('gestion_eau','compteurs')")


def creer(d, cible):
    """Crée une base vide, prête à recevoir les copropriétaires et les lots."""
    debut = m.date_valide(d["debut"])
    if debut[8:] != "01":
        raise Erreur("Un exercice commence le premier jour d'un mois.")
    if not str(d.get("immeuble", "")).strip():
        raise Erreur("Le nom de l'immeuble est obligatoire.")
    mois = [int(x) for x in d.get("mois") or []]
    if not mois or not set(mois) <= set(range(1, 13)):
        raise Erreur("Choisissez au moins un mois d'appel de fonds.")
    tmp = cible + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = base.creer(tmp)
    try:
        db.execute("BEGIN")
        for l in PLAN.splitlines():
            numero, libelle = l.split(" ", 1)
            libelle, _, recup = libelle.partition("|")
            db.execute(
                "INSERT INTO compte(numero,libelle,recuperable,sans_tva) VALUES(?,?,?,?)",
                (numero, libelle, float(recup or 0), int(numero.startswith("616"))),
            )
        db.executemany("INSERT INTO journal(code,libelle) VALUES(?,?)", JOURNAUX.items())
        for b in d.get("banques") or ["Compte courant"]:
            ajouter_banque(db, b)
        for i, c in enumerate(
            dict.fromkeys(["Charges générales", *(x.strip() for x in d.get("cles") or [] if x.strip())]), 1
        ):
            db.execute("INSERT INTO cle(id,libelle) VALUES(?,?)", (i, c))
        db.execute("INSERT INTO exercice VALUES(?,?,?,NULL)", (int(debut[:4]), debut, m.fin_exercice(debut)))
        # Parts égales, en pourcentages entiers ; le premier appel de l'exercice prend le reste.
        ordre = sorted(set(mois), key=lambda x: (x - int(debut[5:7])) % 12)
        part = 100 // len(ordre)
        for x in range(1, 13):
            db.execute(
                "INSERT INTO echeance VALUES(?,?,?)",
                (int(debut[:4]), x, 0 if x not in ordre else part + (100 - part * len(ordre) if x == ordre[0] else 0)),
            )
        valeurs = TEXTES | {k: str(d.get(k) or "").strip() for k in ADRESSES}
        db.executemany("INSERT INTO parametre VALUES(?,?)", valeurs.items())
        m.choisir_gestion_eau(db, d.get("gestion_eau") or "commune")
        if d.get("exemple"):
            _exemple(db, debut)
            db.execute("INSERT INTO parametre VALUES('essai','1')")
        db.execute("COMMIT")
    except BaseException:
        db.close()
        os.remove(tmp)
        raise
    db.close()
    os.replace(tmp, cible)


def creer_exemple(cible):
    """Copropriété fictive, pour découvrir l'application. Tous les noms et montants sont inventés."""
    debut = f"{datetime.date.today().year}-01-01"
    creer(
        dict(
            debut=debut,
            immeuble="Résidence des Tilleuls",
            immeuble_adresse="12 rue de l'Exemple",
            syndicat="Syndicat des copropriétaires",
            adresse="12 rue de l'Exemple",
            cp="99999",
            ville="VILLE EXEMPLE",
            email="syndic@exemple.invalid",
            ordre="Syndicat Résidence des Tilleuls",
            mois=[1, 4, 7, 10],
            cles=["Bâtiment A", "Bâtiment B"],
            banques=["Compte courant", "Livret fonds de travaux"],
            gestion_eau="compteurs",
            exemple=True,
        ),
        cible,
    )


def _exemple(db, debut):
    """Remplit l'exemple fictif : fournisseurs, écritures, appels, relevés d'eau et assemblée."""
    a = int(debut[:4])
    personnes = [
        ("Mme", "MARTIN Claire", "", "", "12 rue de l'Exemple", "Appartement 1"),
        ("M.", "DURAND Paul", "Mme", "PETIT Anne", "12 rue de l'Exemple", "Appartement 2"),
        ("", "SCI DU PARC", "", "", "3 avenue Imaginaire", "Bâtiment C, escalier 2"),
        ("M. et Mme", "BERNARD Louis", "", "", "12 rue de l'Exemple", ""),
    ]
    for i, (c1, n1, c2, n2, a1, a2) in enumerate(personnes, 1):
        num = str(20000 + i)
        db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", ("45" + num, n1 + (f" et {n2}" if n2 else "")))
        db.execute(
            """INSERT INTO coproprietaire(numero,civilite,nom,civilite2,nom2,adresse1,adresse2,cp,ville,compte,entree)
            VALUES(?,?,?,?,?,?,?,'99999','VILLE EXEMPLE',?,?)""",
            (num, c1, n1, c2, n2, a1, a2, "45" + num, f"{a - 5}-03-01"),
        )
    for lot, copro, typ, bat, general in (
        (1, 1, "Logement", "A", 220),
        (2, 2, "Logement", "A", 260),
        (3, 3, "Logement", "B", 240),
        (4, 4, "Logement", "B", 230),
        (5, 2, "Garage", "A", 25),
        (6, 4, "Garage", "A", 25),
    ):
        db.execute(
            "INSERT INTO lot(numero,coproprietaire,type,batiment) VALUES(?,?,?,?)", (lot, str(20000 + copro), typ, bat)
        )
        db.execute("INSERT INTO tantieme VALUES(?,1,?)", (lot, general))
        if typ == "Logement":
            db.execute("INSERT INTO tantieme VALUES(?,?,?)", (lot, 2 if bat == "A" else 3, general))
    for i, n in enumerate(("Assurances Exemple", "Nettoyage Exemple", "Eau Exemple"), 1):
        db.execute("INSERT INTO compte(numero,libelle) VALUES(?,?)", (f"40{i:04d}", n))
        db.execute("INSERT INTO fournisseur(numero,nom,compte) VALUES(?,?,?)", (f"{i:04d}", n, f"40{i:04d}"))
    for annee, hausse in ((a, 1), (a + 1, 1.02)):
        for compte, cle, montant in (
            ("616000", 1, 2400),
            ("621300", 1, 100),
            ("601000", 1, 1800),
            ("611000", 2, 1500),
            ("611000", 3, 1300),
            ("105000", 1, 1000),
        ):
            db.execute("INSERT INTO budget VALUES(?,?,?,?)", (annee, compte, cle, round(montant * hausse) * 100))
    for l in (
        (
            "Contrat",
            "Assurance multirisque",
            "Assurances Exemple\n1 place Imaginaire",
            "",
            f"{a}-12-31",
            "Contrat n° 000000",
            "",
            0,
        ),
        ("Équipement", "Digicode", "", "", "", "oui", "", 0),
        ("Équipement", "Ascenseur", "", "", "", "non", "", 0),
        ("Conseil syndical", "Mme MARTIN Claire", "", "", "", "", "", 0),
        ("Diagnostic", "DPE collectif", "Diagnostics Exemple", f"{a - 2}-06-15", "", "Classe D", "", 0),
        ("Travaux", "Ravalement du bâtiment A", "Façades Exemple", str(a - 3), "", "", f"{a - 4}-05-20", 1850000),
    ):
        db.execute(
            "INSERT INTO carnet(rubrique,objet,prestataire,debut,fin,notes,decision,montant) VALUES(?,?,?,?,?,?,?,?)", l
        )
    db.executemany(
        "INSERT INTO parametre VALUES(?,?)",
        [
            ("carnet_syndic_nom", "Mme MARTIN Claire"),
            ("carnet_construction", "1975"),
            ("carnet_etages", "RDC + 2"),
            ("carnet_cle1", "1"),
        ],
    )
    m.ouvrir_soldes(db, {"512100": 420000, "103100": -300000, "105000": -120000, "4520002": 15000, "4520004": -15000})
    m.valider_appel(db, debut, "budget", "Appel de fonds, 1er trimestre", "701001")
    jour = lambda mois, j: f"{a}-{mois:02d}-{j:02d}"
    for copro in ("4520001", "4520003"):
        m.virement(db, jour(1, 12), "B1", "Règlement appel de fonds", "512100", copro, m.solde(db, copro))
    m.virement(db, jour(1, 20), "AC", "Assurance de l'immeuble", "616000", "400001", 235000, 1)
    m.virement(db, jour(1, 25), "B1", "Assurance de l'immeuble", "400001", "512100", 235000, 1)
    m.virement(db, jour(2, 5), "AC", "Nettoyage du bâtiment A", "611000", "400002", 12500, 2)
