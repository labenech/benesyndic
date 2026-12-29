"""Recharger une sauvegarde : contrôle du fichier, aperçu avant de confirmer, puis remplacement des données de la
copropriété ouverte.
"""

import base64
import os
import re
import shutil
import sqlite3
import tempfile

import base
import configuration
import courriers
import factures
from metier import Erreur, lignes, un

NOM = re.compile(r"syndic-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)-(.+)\.sqlite")
MOTIFS = {
    "demarrage": "au démarrage",
    "manuelle": "à votre demande",
    "avant-mise-a-jour": "avant une mise à jour",
    "avant-restauration": "avant de recharger une sauvegarde",
    "avant-rangement": "avant le rangement des données",
    "avant-reprise": "avant une nouvelle reprise",
    "avant-correction": "avant une correction",
    "avant-suppression-assemblee": "avant la suppression d'une assemblée",
    "essai": "exemple fictif",
}
PAS_UNE_SAUVEGARDE = "Ce fichier n'est pas une sauvegarde de BénéSyndic."


def liste():
    """Sauvegardes de la copropriété ouverte, la plus récente d'abord."""
    d, res = base.sauvegardes(), []
    for f in sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []:
        r = NOM.fullmatch(f)
        if r:
            a, mo, j, h, mi, _, motif = r.groups()
            libelle = MOTIFS.get(motif) or re.sub(
                r"^avant-(cloture|annulation)-(\d+)$",
                lambda x: f"avant {'la clôture' if x[1] == 'cloture' else 'l’annulation de la clôture'} de {x[2]}",
                motif,
            )
            res.append(
                dict(nom=f, date=f"{j}/{mo}/{a} à {h}:{mi}", motif=libelle, taille=os.path.getsize(os.path.join(d, f)))
            )
    return res


def _colonnes(db):
    return {
        t: {r["name"] for r in db.execute(f"PRAGMA table_xinfo({t})")}
        for (t,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite!_%' ESCAPE '!'"
        ).fetchall()
    }


def preparer(d, dossier, evoluer):
    """Copie la sauvegarde dans un dossier temporaire, la contrôle et la met à niveau.

    L'original n'est jamais modifié.
    """
    copie = os.path.join(dossier, "copie.sqlite")
    if d.get("contenu"):
        try:
            octets = base64.b64decode(d["contenu"], validate=True)
        except ValueError:
            raise Erreur("Fichier illisible.")
        with open(copie, "wb") as f:
            f.write(octets)
    else:
        if d.get("nom") not in {x["nom"] for x in liste()}:
            raise Erreur("Sauvegarde introuvable.")
        shutil.copyfile(os.path.join(base.sauvegardes(), d["nom"]), copie)
    with open(copie, "rb") as f:
        if f.read(16) != b"SQLite format 3\0":
            raise Erreur(PAS_UNE_SAUVEGARDE)
    db = base.ouvrir(copie)
    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Erreur("Cette sauvegarde est abîmée : elle ne peut pas être rechargée.")
        if un(db, "SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')") or not {
            "parametre",
            "exercice",
            "ecriture",
            "coproprietaire",
            "lot",
        } <= set(_colonnes(db)):
            raise Erreur(PAS_UNE_SAUVEGARDE)
        if base.version(db) > len(base.MISES_A_JOUR):
            raise Erreur(
                "Cette sauvegarde vient d'une version plus récente de BénéSyndic : installez d'abord cette version."
            )
        evoluer(db)
        neuve = base.creer(":memory:")
        attendu = _colonnes(neuve)
        neuve.close()
        if (
            _colonnes(db) != attendu
            or not un(db, "SELECT 1 FROM exercice")
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise Erreur(PAS_UNE_SAUVEGARDE)
        return db
    except sqlite3.Error:
        db.close()
        raise Erreur("Cette sauvegarde est abîmée ou n'est pas une sauvegarde de BénéSyndic.")
    except BaseException:
        db.close()
        raise


def resume(db):
    """Ce que contient une base, pour la reconnaître avant de confirmer."""
    ecritures, derniere = db.execute("SELECT count(*), max(date) FROM ecriture").fetchone()
    return dict(
        immeuble=un(db, "SELECT valeur FROM parametre WHERE nom='immeuble'") or "",
        ecritures=ecritures,
        derniere=derniere or "",
        exercice=un(db, "SELECT min(annee) FROM exercice WHERE cloture_le IS NULL"),
        coproprietaires=un(db, "SELECT count(*) FROM coproprietaire"),
        lots=un(db, "SELECT count(*) FROM lot"),
        assemblees=un(db, "SELECT count(*) FROM assemblee"),
        factures=un(db, "SELECT count(*) FROM facture"),
    )


def _alertes(db, avant):
    """Ce qui serait perdu en rechargeant cette sauvegarde."""
    r = []
    if avant:
        actuelle = base.ouvrir()
        try:
            noms = lambda x: {(c["numero"], c["nom"]) for c in lignes(x, "SELECT numero, nom FROM coproprietaire")}
            if resume(db)["immeuble"] != avant["immeuble"] or (noms(actuelle) and not noms(db) & noms(actuelle)):
                r.append(
                    f"Cette sauvegarde semble venir d'une autre copropriété. Elle remplacerait les données de « {avant['immeuble']} »."
                )
        finally:
            actuelle.close()
    elif resume(db)["immeuble"] in {c["nom"] for c in base.coproprietes()}:
        r.append(
            "Une copropriété du même nom est déjà dans BénéSyndic. Pour revenir en arrière, ouvrez-la et utilisez « Sauvegardes » : ici, une seconde copropriété serait créée."
        )
    fichiers = [x["fichier"] for x in lignes(db, "SELECT fichier FROM facture")]
    absents = sum(not factures.emplacement(f) for f in fichiers)
    if absents:
        r.append(
            f"{absents} facture{'s' if absents > 1 else ''} PDF manque{'nt' if absents > 1 else ''} sur ce PC. Les sauvegardes ne contiennent pas les PDF : recopiez le dossier « factures » dans {base.dossier()}."
        )
    sans_pdf = courriers.absents(db)
    if sans_pdf:
        r.append(
            f"Les courriers PDF de {sans_pdf} envoi{'s' if sans_pdf > 1 else ''} (appels, répartitions ou relances) ne sont pas sur ce PC. Recopiez le dossier « documents » dans {base.dossier()}. Sinon, BénéSyndic peut les créer à nouveau, avec les coordonnées d'aujourd'hui."
        )
    return r


def apercu(d, evoluer):
    """Contenu d'une sauvegarde, sans rien changer."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = preparer(d, tmp, evoluer)
        try:
            avant = None
            if base.existe():
                actuelle = base.ouvrir()
                try:
                    avant = resume(actuelle)
                finally:
                    actuelle.close()
            return dict(sauvegarde=resume(db), actuel=avant, alertes=_alertes(db, avant))
        finally:
            db.close()


def restaurer(d, evoluer):
    """Remplace les données, après une copie de l'état actuel. Renvoie le nom de cette copie."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = preparer(d, tmp, evoluer)
        try:
            copie = None
            if base.existe():
                copie = base.sauvegarder("avant-restauration")
                _garder_extranet(db)
            configuration.deplacer(db, restauration=True)
            os.makedirs(base.dossier(), exist_ok=True)
            cible = sqlite3.connect(base.fichier(), timeout=10)
            try:
                db.backup(cible)
            finally:
                cible.close()
            return dict(copie=copie)
        finally:
            db.close()


def _garder_extranet(db):
    """L'extranet décrit des fichiers et des partages qui existent en dehors de la base : revenir en arrière ne les
    défait pas.
    """
    actuelle = base.ouvrir()
    try:
        db.execute("BEGIN")
        db.execute("DELETE FROM extranet")
        db.execute("DELETE FROM parametre WHERE nom LIKE 'extranet!_%' ESCAPE '!'")
        db.executemany(
            "INSERT INTO extranet VALUES(?,?,?,?)", [tuple(r) for r in actuelle.execute("SELECT * FROM extranet")]
        )
        db.executemany(
            "INSERT INTO parametre VALUES(?,?)",
            [tuple(r) for r in actuelle.execute("SELECT * FROM parametre WHERE nom LIKE 'extranet!_%' ESCAPE '!'")],
        )
        db.execute("COMMIT")
    finally:
        actuelle.close()
