"""Accès aux bases SQLite (une par copropriété), schéma et sauvegardes."""

import contextlib
import contextvars
import datetime
import os
import re
import sqlite3

VERSION = "2.2.11"  # affichée dans le menu ; à augmenter à chaque livraison
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DONNEES = os.environ.get("SYNDIC_DONNEES") or os.path.join(RACINE, "donnees")

# Chaque copropriété a son dossier, « donnees/coproprietes/1 », « 2 », etc. : base, sauvegardes, factures et documents.
# Chaque requête choisit la sienne : rien n'est partagé entre elles.
_ouverte = contextvars.ContextVar("copropriete", default="1")


def choisir(ident):
    """Copropriété sur laquelle travaille la requête en cours."""
    if not re.fullmatch(r"[1-9]\d{0,5}", ident):
        raise ValueError("copropriété inconnue")
    _ouverte.set(ident)


def copropriete():
    return _ouverte.get()


@contextlib.contextmanager
def dans(ident):
    """« with dans(numéro) » : travaille un moment sur une autre copropriété."""
    jeton = _ouverte.set(ident)
    try:
        yield
    finally:
        _ouverte.reset(jeton)


def _a_ranger():
    """Vrai tant que la base de la première copropriété est encore directement dans « donnees », comme avant la
    version 1.26.
    """
    return os.path.isfile(os.path.join(DONNEES, "syndic.sqlite")) and not os.path.exists(
        os.path.join(DONNEES, "coproprietes", "1", "syndic.sqlite")
    )


def dossier():
    return DONNEES if copropriete() == "1" and _a_ranger() else os.path.join(DONNEES, "coproprietes", copropriete())


def fichier():
    return os.path.join(dossier(), "syndic.sqlite")


def sauvegardes():
    return os.path.join(dossier(), "sauvegardes")


def _dossiers():
    d = os.path.join(DONNEES, "coproprietes")
    return sorted((x for x in os.listdir(d) if re.fullmatch(r"[1-9]\d{0,5}", x)), key=int) if os.path.isdir(d) else []


def coproprietes():
    """Copropriétés présentes sur ce PC : [{id, nom, adresse}]."""
    res = []
    for ident in ["1", *(x for x in _dossiers() if x != "1")]:
        with dans(ident):
            if not existe():
                continue
            c = dict(id=ident, nom="", adresse="", fichier=fichier())
            try:
                db = ouvrir()
                try:
                    p = dict(
                        tuple(r)
                        for r in db.execute(
                            "SELECT nom, valeur FROM parametre WHERE nom IN ('immeuble','immeuble_adresse')"
                        )
                    )
                finally:
                    db.close()
                c |= dict(nom=p.get("immeuble", ""), adresse=p.get("immeuble_adresse", ""))
            except sqlite3.Error:
                c["nom"] = "Données illisibles"
            c["nom"] = c["nom"] or f"Copropriété {ident}"
            res.append(c)
    return res


avis = []  # messages sur le rangement des données, montrés sur le tableau de bord jusqu'à la fermeture


class RangementIncomplet(Exception):
    """Une partie des données n'a pu être ni déplacée ni remise en place : il ne faut pas ouvrir l'application."""


def ranger():
    """Avant la version 1.26, la première copropriété était directement dans « donnees » : elle passe dans « donnees/coproprietes/1 ».

    La base est déplacée en dernier. Tant qu'elle n'a pas bougé, l'ancien emplacement reste le seul actif : un déplacement interrompu
    reprend au démarrage suivant. Si un fichier est bloqué, tout revient à sa place. Rien n'est jamais remplacé ni effacé.
    """
    avis.clear()
    neuf, ancienne = os.path.join(DONNEES, "coproprietes", "1"), os.path.join(DONNEES, "syndic.sqlite")
    if os.path.isfile(ancienne) and not _a_ranger():
        avis.append(
            f"Deux bases existent pour la première copropriété. Celle de {neuf} est utilisée. L'autre, {ancienne}, a sans doute été créée en relançant une ancienne version : "
            "elle est ignorée. Vérifiez qu'elle ne contient rien d'utile avant de la retirer."
        )
        return
    a_deplacer = [
        n
        for n in ("sauvegardes", "factures", "documents", "complements.json", "syndic.sqlite")
        if os.path.exists(os.path.join(DONNEES, n))
    ]
    if not a_deplacer:
        return
    if _a_ranger():
        with dans("1"):
            # Termine une écriture interrompue par une coupure : aucun fichier annexe ne reste à côté de la base.
            db = ouvrir()
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("COMMIT")
            finally:
                db.close()
            if any(os.path.exists(ancienne + x) for x in ("-journal", "-wal")):
                raise sqlite3.OperationalError("un autre programme utilise la base")
            sauvegarder("avant-rangement")
        a_deplacer = list(dict.fromkeys(["sauvegardes", *a_deplacer]))
    faits = []

    def deplacer(source, cible):
        if os.path.isdir(source) and os.path.isdir(cible):  # suite d'un déplacement interrompu
            for n in sorted(os.listdir(source)):
                deplacer(os.path.join(source, n), os.path.join(cible, n))
            if not os.listdir(source):
                os.rmdir(source)
            return
        if os.path.exists(cible):
            racine, ext = os.path.splitext(cible)
            cible = next(c for c in (f"{racine}-ancien{i or ''}{ext}" for i in range(1000)) if not os.path.exists(c))
        os.rename(source, cible)
        faits.append((source, cible))

    try:
        os.makedirs(neuf, exist_ok=True)
        for n in a_deplacer:
            deplacer(os.path.join(DONNEES, n), os.path.join(neuf, n))
    except OSError as e:
        for source, cible in reversed(faits):
            try:
                os.makedirs(os.path.dirname(source), exist_ok=True)
                os.rename(cible, source)
            except OSError:
                raise RangementIncomplet(
                    f"Vos données sont en cours de déplacement de {DONNEES} vers {neuf}, et un fichier est bloqué : {e}. "
                    "Fermez les programmes qui utilisent ces dossiers, puis relancez BénéSyndic : le déplacement reprendra. Rien n'est perdu."
                )
        avis.append(
            f"Les données n'ont pas pu être rangées dans {neuf} : {e}. Elles sont restées à leur place et rien n'est perdu. "
            "Fermez les programmes qui utilisent ce dossier, puis relancez BénéSyndic."
        )
        return
    if "syndic.sqlite" in a_deplacer:
        avis.append(
            f"Les données de votre première copropriété sont maintenant dans {neuf}, comme pour les suivantes. Une copie a été faite avant le déplacement, dans son dossier « sauvegardes »."
        )


def nouvelle():
    """Numéro libre pour une copropriété à créer.

    Un numéro déjà utilisé ne resert pas : son dossier peut contenir des sauvegardes.
    """
    return str(max(map(int, ["1", *_dossiers()])) + 1) if coproprietes() else "1"


# Une clé sans tantième, sans budget et sans écriture n'est pas proposée.
CLES_INUTILES = """UPDATE cle SET active=0
WHERE id NOT IN (SELECT cle FROM tantieme UNION SELECT cle FROM budget UNION SELECT cle FROM ecriture);"""

# Chaque table et chaque colonne est décrite dans docs/base-de-donnees.md.
SCHEMA = """
CREATE TABLE parametre(nom TEXT PRIMARY KEY, valeur TEXT NOT NULL DEFAULT '');
CREATE TABLE exercice(annee INTEGER PRIMARY KEY, debut TEXT NOT NULL, fin TEXT NOT NULL, cloture_le TEXT);
CREATE TABLE compte(numero TEXT PRIMARY KEY, libelle TEXT NOT NULL, recuperable REAL NOT NULL DEFAULT 0, deductible REAL NOT NULL DEFAULT 0);
CREATE TABLE journal(code TEXT PRIMARY KEY, libelle TEXT NOT NULL, compte_banque TEXT);
CREATE TABLE cle(id INTEGER PRIMARY KEY, libelle TEXT NOT NULL);
CREATE TABLE coproprietaire(numero TEXT PRIMARY KEY, civilite TEXT DEFAULT '', nom TEXT NOT NULL, adresse1 TEXT DEFAULT '',
  adresse2 TEXT DEFAULT '', cp TEXT DEFAULT '', ville TEXT DEFAULT '', email TEXT DEFAULT '', email2 TEXT DEFAULT '',
  telephone TEXT DEFAULT '', compte TEXT NOT NULL UNIQUE REFERENCES compte(numero), notes TEXT DEFAULT '');
CREATE TABLE fournisseur(numero TEXT PRIMARY KEY, nom TEXT NOT NULL, adresse TEXT DEFAULT '', cp TEXT DEFAULT '', ville TEXT DEFAULT '',
  telephone TEXT DEFAULT '', email TEXT DEFAULT '', compte TEXT NOT NULL UNIQUE REFERENCES compte(numero));
CREATE TABLE lot(numero INTEGER PRIMARY KEY, coproprietaire TEXT NOT NULL REFERENCES coproprietaire(numero), type TEXT DEFAULT '',
  batiment TEXT DEFAULT '', etage TEXT DEFAULT '', surface TEXT DEFAULT '');
CREATE TABLE tantieme(lot INTEGER REFERENCES lot(numero), cle INTEGER REFERENCES cle(id), valeur REAL NOT NULL, PRIMARY KEY(lot, cle));
CREATE TABLE mutation(id INTEGER PRIMARY KEY, date TEXT NOT NULL, lot INTEGER NOT NULL REFERENCES lot(numero), vendeur TEXT NOT NULL, acquereur TEXT NOT NULL);
CREATE TABLE budget(annee INTEGER, compte TEXT REFERENCES compte(numero), cle INTEGER REFERENCES cle(id), montant INTEGER NOT NULL, PRIMARY KEY(annee, compte, cle));
CREATE TABLE echeance(mois INTEGER PRIMARY KEY, pourcent REAL NOT NULL);
CREATE TABLE releve_eau(annee INTEGER, lot INTEGER REFERENCES lot(numero), ancien REAL, nouveau REAL, PRIMARY KEY(annee, lot));
CREATE TABLE ecriture(id INTEGER PRIMARY KEY, piece INTEGER, date TEXT NOT NULL, journal TEXT NOT NULL REFERENCES journal(code), libelle TEXT NOT NULL,
  compte TEXT NOT NULL REFERENCES compte(numero), contrepartie TEXT DEFAULT '', cle INTEGER NOT NULL DEFAULT 0,
  debit INTEGER NOT NULL DEFAULT 0, credit INTEGER NOT NULL DEFAULT 0, reference TEXT DEFAULT '', releve TEXT);
CREATE INDEX ecriture_compte ON ecriture(compte, date);
CREATE INDEX ecriture_date ON ecriture(date);
CREATE INDEX ecriture_piece ON ecriture(piece);
CREATE TABLE appel(id INTEGER PRIMARY KEY, piece INTEGER, date TEXT NOT NULL, fin TEXT NOT NULL, nature TEXT NOT NULL, libelle TEXT NOT NULL, compte_credit TEXT NOT NULL, edite_le TEXT NOT NULL);
CREATE TABLE appel_ligne(appel INTEGER REFERENCES appel(id), lot INTEGER, coproprietaire TEXT, cle INTEGER, a_repartir INTEGER, total REAL, base REAL, montant INTEGER);
CREATE TABLE cloture_ligne(annee INTEGER, coproprietaire TEXT, cle INTEGER, a_repartir INTEGER, total REAL, base REAL, montant INTEGER, recuperable INTEGER);
CREATE TABLE cloture_solde(annee INTEGER, coproprietaire TEXT, appele INTEGER, solde_avant INTEGER, PRIMARY KEY(annee, coproprietaire));
CREATE TABLE relance(id INTEGER PRIMARY KEY, date TEXT NOT NULL, coproprietaire TEXT NOT NULL, niveau INTEGER NOT NULL, montant INTEGER NOT NULL);
CREATE TABLE carnet(id INTEGER PRIMARY KEY, rubrique TEXT NOT NULL, objet TEXT NOT NULL, prestataire TEXT DEFAULT '', debut TEXT DEFAULT '', fin TEXT DEFAULT '', notes TEXT DEFAULT '');
"""

# Évolutions successives : MISES_A_JOUR[n] fait passer la base de la version n à n+1.
MISES_A_JOUR = [
    """
ALTER TABLE coproprietaire ADD COLUMN emails TEXT NOT NULL DEFAULT '';
UPDATE coproprietaire SET emails=trim(coalesce(email,'')||char(10)||coalesce(email2,''), char(10));
CREATE TABLE budget_doute(annee INTEGER, cle INTEGER, PRIMARY KEY(annee, cle));
CREATE TABLE envoi(id INTEGER PRIMARY KEY, date TEXT NOT NULL, document TEXT NOT NULL, coproprietaire TEXT NOT NULL,
  destinataires TEXT NOT NULL, objet TEXT NOT NULL, erreur TEXT);
""",
    """
ALTER TABLE appel_ligne ADD COLUMN compte TEXT NOT NULL DEFAULT '';
UPDATE appel_ligne SET compte=(SELECT compte_credit FROM appel WHERE id=appel);
CREATE TABLE controle(annee INTEGER, compte TEXT, solde INTEGER NOT NULL, le TEXT NOT NULL, PRIMARY KEY(annee, compte));
""",
    """
ALTER TABLE coproprietaire ADD COLUMN civilite2 TEXT NOT NULL DEFAULT '';
ALTER TABLE coproprietaire ADD COLUMN nom2 TEXT NOT NULL DEFAULT '';
ALTER TABLE coproprietaire ADD COLUMN entree TEXT NOT NULL DEFAULT '';
ALTER TABLE coproprietaire ADD COLUMN sortie TEXT NOT NULL DEFAULT '';
ALTER TABLE coproprietaire ADD COLUMN nom_complet TEXT AS (nom || CASE WHEN nom2='' THEN '' ELSE ' et ' || nom2 END) VIRTUAL;
ALTER TABLE coproprietaire ADD COLUMN intitule TEXT AS (trim(civilite || ' ' || nom) || CASE WHEN nom2='' THEN '' ELSE ' et ' || trim(civilite2 || ' ' || nom2) END) VIRTUAL;
UPDATE compte SET libelle='Compte absent du plan (reprise)' WHERE libelle LIKE 'Compte absent du plan %';
DELETE FROM parametre WHERE nom LIKE 'dossier!_%' ESCAPE '!' AND nom<>'dossier_reprise';
""",
    """
ALTER TABLE coproprietaire ADD COLUMN syndicat INTEGER NOT NULL DEFAULT 0;
""",
    """
CREATE TABLE origine(tbl TEXT, cle TEXT, col TEXT, valeur TEXT NOT NULL, PRIMARY KEY(tbl, cle, col));
""",
    """
ALTER TABLE carnet ADD COLUMN decision TEXT NOT NULL DEFAULT '';
ALTER TABLE carnet ADD COLUMN montant INTEGER NOT NULL DEFAULT 0;
ALTER TABLE lot ADD COLUMN coef_nature TEXT NOT NULL DEFAULT '';
ALTER TABLE lot ADD COLUMN coef_niveau TEXT NOT NULL DEFAULT '';
UPDATE carnet SET rubrique='Contrat' WHERE rubrique='Assurance';
UPDATE carnet SET objet=rubrique||' : '||objet, rubrique='Information' WHERE rubrique NOT IN ('Contrat','Équipement','Diagnostic','Travaux','Information');
UPDATE carnet SET notes=trim(coalesce(notes,'')||char(10)||prestataire, char(10)), prestataire='' WHERE rubrique IN ('Équipement','Information') AND prestataire<>'';
UPDATE carnet SET notes=trim(coalesce(notes,'')||char(10)||'Début : '||strftime('%d/%m/%Y',debut), char(10)), debut=CASE rubrique WHEN 'Travaux' THEN substr(debut,1,4) ELSE '' END
  WHERE rubrique NOT IN ('Diagnostic','Information') AND length(debut)=10;
UPDATE carnet SET notes=trim(coalesce(notes,'')||char(10)||'Fin : '||strftime('%d/%m/%Y',fin), char(10)), fin='' WHERE rubrique<>'Contrat' AND length(fin)=10;
""",
    """
ALTER TABLE ecriture ADD COLUMN tva INTEGER;
""",
    """
CREATE TABLE releve(id INTEGER PRIMARY KEY, compte TEXT NOT NULL REFERENCES compte(numero), fichier TEXT NOT NULL, debut TEXT NOT NULL, fin TEXT NOT NULL,
  solde_avant INTEGER, solde_apres INTEGER, iban TEXT NOT NULL DEFAULT '', lu_le TEXT NOT NULL);
CREATE TABLE releve_ligne(id INTEGER PRIMARY KEY, releve INTEGER NOT NULL REFERENCES releve(id), date TEXT NOT NULL, libelle TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', montant INTEGER NOT NULL);
CREATE TABLE releve_lien(ligne INTEGER NOT NULL REFERENCES releve_ligne(id), ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id));
""",
    """
ALTER TABLE releve_lien RENAME TO releve_lien_ancien;
CREATE TABLE releve_lien(ligne INTEGER NOT NULL REFERENCES releve_ligne(id), ecriture INTEGER NOT NULL REFERENCES ecriture(id), PRIMARY KEY(ligne, ecriture));
INSERT INTO releve_lien SELECT ligne, ecriture FROM releve_lien_ancien;
DROP TABLE releve_lien_ancien;
""",
    """
CREATE TABLE facture(id INTEGER PRIMARY KEY, piece INTEGER NOT NULL, nom TEXT NOT NULL, fichier TEXT NOT NULL UNIQUE, empreinte TEXT NOT NULL UNIQUE);
CREATE TABLE facture_siren(siren TEXT PRIMARY KEY, compte TEXT NOT NULL REFERENCES compte(numero));
""",
    """
CREATE TABLE extranet(cle TEXT PRIMARY KEY, chemin TEXT NOT NULL, empreinte TEXT NOT NULL, le TEXT NOT NULL);
""",
    """
CREATE TABLE assemblee(id INTEGER PRIMARY KEY, date TEXT NOT NULL, heure TEXT NOT NULL DEFAULT '', lieu TEXT NOT NULL DEFAULT '', precisions TEXT NOT NULL DEFAULT '',
  nature TEXT NOT NULL DEFAULT 'annuelle', cle INTEGER NOT NULL, annee INTEGER NOT NULL, convoquee_le TEXT NOT NULL DEFAULT '', consultation TEXT NOT NULL DEFAULT '',
  pieces TEXT NOT NULL DEFAULT '', autres_pieces TEXT NOT NULL DEFAULT '', president TEXT NOT NULL DEFAULT '', scrutateurs TEXT NOT NULL DEFAULT '', secretaire TEXT NOT NULL DEFAULT '',
  ouverture TEXT NOT NULL DEFAULT '', cloture TEXT NOT NULL DEFAULT '', terminee_le TEXT NOT NULL DEFAULT '');
CREATE TABLE resolution(id INTEGER PRIMARY KEY, assemblee INTEGER NOT NULL REFERENCES assemblee(id), rang INTEGER NOT NULL, titre TEXT NOT NULL, texte TEXT NOT NULL DEFAULT '',
  majorite TEXT NOT NULL, cle INTEGER, sous INTEGER NOT NULL DEFAULT 0, retiree INTEGER NOT NULL DEFAULT 0, second INTEGER NOT NULL DEFAULT 0,
  texte_adopte TEXT NOT NULL DEFAULT '', commentaire TEXT NOT NULL DEFAULT '');
CREATE TABLE assemblee_presence(assemblee INTEGER NOT NULL REFERENCES assemblee(id), coproprietaire TEXT NOT NULL, mode TEXT NOT NULL, mandataire TEXT NOT NULL DEFAULT '',
  mandataire_nom TEXT NOT NULL DEFAULT '', en_blanc INTEGER NOT NULL DEFAULT 0, recu_le TEXT NOT NULL DEFAULT '', second_vote INTEGER NOT NULL DEFAULT 0,
  arrivee TEXT NOT NULL DEFAULT '', depart TEXT NOT NULL DEFAULT '', PRIMARY KEY(assemblee, coproprietaire));
CREATE TABLE assemblee_voix(assemblee INTEGER NOT NULL REFERENCES assemblee(id), cle INTEGER NOT NULL, coproprietaire TEXT NOT NULL, nom TEXT NOT NULL, adresse TEXT NOT NULL,
  lots TEXT NOT NULL, voix REAL NOT NULL, reduit INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(assemblee, cle, coproprietaire));
CREATE TABLE vote(resolution INTEGER NOT NULL REFERENCES resolution(id), coproprietaire TEXT NOT NULL, tour INTEGER NOT NULL, choix TEXT NOT NULL, PRIMARY KEY(resolution, coproprietaire, tour));
""",
    # Phrases d'origine retirées des courriers : le titre et la période suffisent.
    """UPDATE parametre SET valeur='' WHERE nom IN ('texte_appel','texte_repartition')
    AND valeur LIKE 'Veuillez trouver ci-dessous%';""",
    # Clés actives : celles qui ont des tantièmes ou qui ont servi.
    "ALTER TABLE cle ADD COLUMN active INTEGER NOT NULL DEFAULT 1;" + CLES_INUTILES,
    # Dossiers de l'extranet renommés.
    """UPDATE extranet SET chemin='1 Dossiers communs'||substr(chemin,length('1 Commun à tous')+1)
    WHERE chemin LIKE '1 Commun à tous/%';UPDATE extranet
    SET chemin='2 Dossiers privés'||substr(chemin,length('2 Dossiers privés (ne pas partager)')+1)
    WHERE chemin LIKE '2 Dossiers privés (ne pas partager)/%';""",
    # Budgets vérifiés par l'utilisateur.
    "CREATE TABLE budget_verifie(annee INTEGER PRIMARY KEY, le TEXT NOT NULL, commentaire TEXT NOT NULL DEFAULT '');",
    # Un calendrier des appels par exercice : l'ancien vaut pour l'exercice en cours, et pour les suivants déjà appelés.
    """ALTER TABLE echeance RENAME TO echeance_ancienne;
CREATE TABLE echeance(annee INTEGER NOT NULL, mois INTEGER NOT NULL, pourcent REAL NOT NULL, PRIMARY KEY(annee, mois));
INSERT INTO echeance SELECT x.annee, e.mois, e.pourcent FROM echeance_ancienne e JOIN exercice x ON x.cloture_le IS NULL
  AND (x.annee=(SELECT min(annee) FROM exercice WHERE cloture_le IS NULL) OR EXISTS(SELECT 1 FROM ecriture WHERE journal='AP' AND compte LIKE '701%' AND date BETWEEN x.debut AND x.fin));
DROP TABLE echeance_ancienne;
UPDATE origine SET cle=(SELECT min(annee) FROM exercice WHERE cloture_le IS NULL) WHERE tbl='echeance' AND EXISTS(SELECT 1 FROM exercice WHERE cloture_le IS NULL);""",
    # Avance de trésorerie de chaque lot, et écritures de banque qui n'auront jamais d'opération en face.
    """CREATE TABLE avance_lot(id INTEGER PRIMARY KEY, lot INTEGER NOT NULL REFERENCES lot(numero), date TEXT NOT NULL, montant INTEGER NOT NULL, origine TEXT NOT NULL, piece INTEGER);
CREATE TABLE regularisation(ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id) ON DELETE CASCADE, motif TEXT NOT NULL DEFAULT '');""",
    # Opérations de la banque qui s'annulent, et historique des modifications faites à la main.
    """CREATE TABLE releve_annulation(ligne INTEGER PRIMARY KEY REFERENCES releve_ligne(id) ON DELETE CASCADE, retour INTEGER NOT NULL UNIQUE REFERENCES releve_ligne(id) ON DELETE CASCADE);
CREATE TABLE modification(id INTEGER PRIMARY KEY, groupe INTEGER NOT NULL, le TEXT NOT NULL, tbl TEXT NOT NULL, ligne INTEGER NOT NULL, avant TEXT, apres TEXT, origine TEXT NOT NULL, annulee_le TEXT);""",
    # Dépenses sans TVA d'après leur compte (les assurances), et petits écarts acceptés avec la banque.
    """ALTER TABLE compte ADD COLUMN sans_tva INTEGER NOT NULL DEFAULT 0;
UPDATE compte SET sans_tva=1 WHERE numero LIKE '616%';
CREATE TABLE releve_ecart(ligne INTEGER PRIMARY KEY REFERENCES releve_ligne(id) ON DELETE CASCADE, montant INTEGER NOT NULL, motif TEXT NOT NULL);""",
    # Eau : mode de calcul de chaque année, m³ et abonnement des factures. Contrôle : remarques classées par l'utilisateur.
    """CREATE TABLE eau(annee INTEGER PRIMARY KEY REFERENCES exercice(annee), mode TEXT NOT NULL, montant INTEGER, m3 REAL, commun INTEGER, abonnement TEXT NOT NULL DEFAULT '{}', communs TEXT);
CREATE TABLE facture_eau(ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id) ON DELETE CASCADE, m3 REAL, abonnement INTEGER);
CREATE TABLE remarque_classee(annee INTEGER REFERENCES exercice(annee), code TEXT NOT NULL, empreinte TEXT NOT NULL, motif TEXT NOT NULL DEFAULT '', le TEXT NOT NULL, PRIMARY KEY(annee, code));""",
    # Comptes approuvés en assemblée (ils remplacent les remarques classées), arrondis soldés, dossiers des courriers.
    """DROP TABLE remarque_classee;
DELETE FROM modification WHERE tbl='remarque_classee';
CREATE TABLE approbation(annee INTEGER PRIMARY KEY REFERENCES exercice(annee), assemblee TEXT NOT NULL DEFAULT '', le TEXT NOT NULL, resultat TEXT NOT NULL);
CREATE TABLE arrondi(ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id) ON DELETE CASCADE, annee INTEGER NOT NULL REFERENCES exercice(annee));
CREATE TABLE courriers(id INTEGER PRIMARY KEY, appel INTEGER UNIQUE REFERENCES appel(id) ON DELETE CASCADE, annee INTEGER UNIQUE REFERENCES exercice(annee), relance TEXT UNIQUE, dossier TEXT NOT NULL UNIQUE, le TEXT NOT NULL DEFAULT '');
INSERT OR REPLACE INTO parametre VALUES('courriers_depuis', strftime('%Y-%m-%d %H:%M:%S','now','localtime'));""",
    # Lot vendu entre la fin de l'exercice et l'assemblée : la différence de charges passe du vendeur à l'acquéreur.
    """CREATE TABLE transfert(ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id) ON DELETE CASCADE, annee INTEGER NOT NULL REFERENCES exercice(annee));
ALTER TABLE approbation ADD COLUMN sans_transfert INTEGER NOT NULL DEFAULT 0;""",
    # Occupation des lots d'un copropriétaire, pour information.
    "ALTER TABLE coproprietaire ADD COLUMN occupation TEXT NOT NULL DEFAULT '';",
    # Avance de trésorerie remboursée au vendeur par le syndicat, qui la réclame à l'acquéreur.
    "CREATE TABLE avance_vente(ecriture INTEGER PRIMARY KEY REFERENCES ecriture(id) ON DELETE CASCADE, mutation INTEGER NOT NULL REFERENCES mutation(id));",
    # Index d'eau tapés au fur et à mesure, avant la validation des consommations.
    "CREATE TABLE index_eau(annee INTEGER, lot INTEGER REFERENCES lot(numero), ancien REAL, nouveau REAL, PRIMARY KEY(annee, lot));",
]


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def mettre_a_niveau(db):
    """Applique les évolutions manquantes ; chacune passe entièrement ou pas du tout."""
    faites = version(db) < len(MISES_A_JOUR)
    for n in range(version(db), len(MISES_A_JOUR)):
        try:
            db.executescript(f"BEGIN;{MISES_A_JOUR[n]}PRAGMA user_version={n + 1};COMMIT;")
        except sqlite3.Error:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    return faites


def existe():
    return os.path.exists(fichier())


def ouvrir(chemin=None):
    """Ouvre une base, avec les liens entre tables contrôlés."""
    db = sqlite3.connect(chemin or fichier(), timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


@contextlib.contextmanager
def connexion():
    """« with base.connexion() as db » : base de la copropriété en cours, refermée quoi qu'il arrive."""
    db = ouvrir()
    try:
        yield db
    finally:
        db.close()


def creer(chemin):
    """Crée une base vide, à la dernière version."""
    db = ouvrir(chemin)
    db.executescript(SCHEMA)
    mettre_a_niveau(db)
    return db


def _nom_libre(d, motif):
    """Réserve le nom d'une nouvelle copie : deux copies faites dans la même seconde ne se remplacent jamais."""
    quand = datetime.datetime.now()
    while True:
        nom = f"syndic-{quand:%Y%m%d-%H%M%S}-{motif}.sqlite"
        try:
            open(os.path.join(d, nom), "xb").close()
            return nom
        except FileExistsError:
            quand += datetime.timedelta(seconds=1)


def sauvegarder(motif, garder=60):
    """Copie cohérente de la base, même si elle est en cours d'utilisation."""
    d = sauvegardes()
    os.makedirs(d, exist_ok=True)
    nom = _nom_libre(d, motif)
    chemin = os.path.join(d, nom)
    src, dst = sqlite3.connect(fichier()), sqlite3.connect(chemin)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    # Seules les copies automatiques du démarrage et celles de la page Utilitaires sont purgées.
    for fin in ("-demarrage.sqlite", "-avant-utilitaires.sqlite"):
        for f in sorted(f for f in os.listdir(d) if f.endswith(fin))[:-garder]:
            os.remove(os.path.join(d, f))
    return nom
