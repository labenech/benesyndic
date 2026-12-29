"""Réglages du logiciel, communs à toutes les copropriétés : donnees/configuration.json.

Les réglages propres à un immeuble (coordonnées, IBAN, textes, comptes utilisés…) restent dans sa base, table parametre.
Une copropriété peut garder sa propre messagerie ou sa propre position d'adresse : ces valeurs sont alors dans sa base,
avec le repère messagerie_propre ou enveloppe_propre, et passent avant les réglages communs.
"""

import json
import os
import threading

import base

GROUPES = {
    "messagerie": (
        "smtp_mode",
        "smtp_expediteur",
        "smtp_utilisateur",
        "smtp_secret",
        "smtp_serveur",
        "smtp_port",
        "smtp_securite",
        "smtp_copie",
        "imap_copie",
        "imap_serveur",
        "imap_port",
        "imap_dossier",
    ),
    "enveloppe": ("plis", "adresse_gauche", "adresse_haut"),
}
_verrou = threading.RLock()


def fichier():
    return os.path.join(base.DONNEES, "configuration.json")


def groupe(nom):
    """Groupe d'un réglage commun, ou None pour un réglage propre à l'immeuble."""
    return next((g for g, noms in GROUPES.items() if nom in noms), None)


def lire():
    """Réglages communs à toutes les copropriétés de ce PC."""
    try:
        with open(fichier(), encoding="utf-8") as f:
            c = json.load(f)
        return {
            g: {k: str(v) for k, v in c[g].items() if k in noms}
            for g, noms in GROUPES.items()
            if isinstance(c.get(g), dict)
        }
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError):
        print(f"Réglages du logiciel illisibles : {fichier()}")
        return {}


def _ecrire(g, valeurs):
    with _verrou:
        c = lire() | {g: valeurs}
        os.makedirs(base.DONNEES, exist_ok=True)
        essai = fichier() + ".nouveau"
        with open(essai, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=2)
        os.replace(essai, fichier())


def fusionner(p):
    """Réglages d'une copropriété, complétés par ceux du logiciel."""
    communs = {k: v for g, valeurs in lire().items() if p.get(f"{g}_propre") != "oui" for k, v in valeurs.items()}
    return p | communs


def _dans_la_base(db, g):
    noms = GROUPES[g]
    return {
        r[0]: r[1]
        for r in db.execute(f"SELECT nom, valeur FROM parametre WHERE nom IN ({','.join('?' * len(noms))})", noms)
    }


def _retirer(db, g):
    db.executemany("DELETE FROM parametre WHERE nom=?", [(k,) for k in (*GROUPES[g], f"{g}_propre")])


def _garder(db, g, valeurs):
    _retirer(db, g)
    db.executemany("INSERT INTO parametre VALUES(?,?)", [*valeurs.items(), (f"{g}_propre", "oui")])


def enregistrer(db, g, valeurs, propre=False):
    """Change un groupe de réglages, pour toutes les copropriétés ou pour celle-ci seulement."""
    p = dict(tuple(r) for r in db.execute("SELECT nom, valeur FROM parametre"))
    etait_propre, communs = p.get(f"{g}_propre") == "oui", lire().get(g)
    if etait_propre and not propre and communs:
        _retirer(db, g)  # retour aux réglages communs, tels quels
        return
    complet = {k: v for k, v in fusionner(p).items() if k in GROUPES[g]} | valeurs
    if propre:
        _garder(db, g, complet)
    else:
        _ecrire(g, complet)
        _retirer(db, g)


def deplacer(db, restauration=False):
    """Avant la version 1.24, tout était dans la base. Les premières valeurs trouvées deviennent les réglages communs ;
    une copropriété qui en avait d'autres les garde. Une ancienne sauvegarde rechargée ne change pas les réglages actuels.
    """
    for g in GROUPES:
        p = _dans_la_base(db, g)
        if not p or db.execute("SELECT 1 FROM parametre WHERE nom=? AND valeur='oui'", (f"{g}_propre",)).fetchone():
            continue
        communs = lire().get(g)
        if not communs:
            _ecrire(g, p)
        elif communs != p and not restauration:
            _garder(db, g, p)
            continue
        _retirer(db, g)
